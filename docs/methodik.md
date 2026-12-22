# Methodik: Annahmen, Stichtagsregeln und Abweichungen vom WI-Konzept

Ergänzung zur [README](../README.md). Die README erklärt *was* das Modell tut und *warum*; dieses Dokument hält
jede einzelne Annahme, jede Regel und jede Abweichung vom WI-Projekt so fest, dass sie im Code wiedergefunden
und nachgeprüft werden kann. Stand: **Modellversion 2.8.3**.

## Inhalt

1. [Überblick](#1-überblick)
2. [Parameter des Modells](#2-parameter-des-modells)
3. [Stichtagsregeln](#3-stichtagsregeln)
4. [Datenaufbereitung](#4-datenaufbereitung)
5. [Rechenweg FCFF](#5-rechenweg-fcff)
6. [Rechenweg FCFE](#6-rechenweg-fcfe)
7. [Ersatzregeln und Abbruch](#7-ersatzregeln-und-abbruch)
8. [Abweichungen vom WI-Konzept](#8-abweichungen-vom-wi-konzept)
9. [Investment-Check und Bewertungsübersicht](#9-investment-check-und-bewertungsübersicht)
10. [Bewusst anders als Damodaran](#10-bewusst-anders-als-damodaran)
11. [Versionen des Modells](#11-versionen-des-modells)
12. [Systematischer Rückblick](#12-systematischer-rückblick)
13. [Anhang: Nutzungsdauer der F&E je Branche](#13-anhang-nutzungsdauer-der-fe-je-branche)

---

## 1 Überblick

| | |
|---|---|
| Methode | Discounted Cashflow nach Damodaran, zwei Phasen: 10 Jahre Projektion mit linearer Konvergenz, danach stabile Phase (Terminal Value) |
| Pfade | **FCFF** (Free Cashflow to Firm, Abzinsung mit WACC) für alle Unternehmen außer Finanzwerten; **FCFE** (Free Cashflow to Equity, Abzinsung mit Eigenkapitalkosten) für Banken und Versicherungen |
| Pfadwahl | Sektor im FMP-Profil gehört zu `FINANCIAL_SECTORS` → FCFE, sonst FCFF (`domain/valuation.py`, `classify`) |
| Ergebnis | fairer Wert je Aktie, Abweichung zum Kurs, vierstufige Indikation (WI Tab. 6.3) |
| Reine Rechenlogik | `app/domain/` (ohne Datenbank, testbar) |
| Daten zum Stichtag | `app/pipeline/inputs.py` (einzige Stelle mit Stichtagslogik) |

Formelnummern wie (3.12) beziehen sich auf das WI-Projekt und stehen ebenso als Kommentar im Code.

---

## 2 Parameter des Modells

Alle Parameter sind Konstanten am Dateianfang. Wer einen ändert, muss `MODEL_VERSION` erhöhen; gespeicherte
Bewertungen älterer Versionen werden dann im Verlauf nicht mehr verwendet, sondern neu gerechnet.

### Bewertung (`app/domain/valuation.py`)

| Konstante | Wert | Bedeutung | Begründung |
|---|---|---|---|
| `FORECAST_YEARS` | 10 | Jahre der expliziten Projektion | WI Kap. 5.1.3 |
| `EXCESS_RETURN_CAP` | 0,05 | stabile Kapital- bzw. Eigenkapitalrendite höchstens Kapitalkosten der stabilen Phase + 5 %-Punkte | WI (3.17), (3.22), WI 9.5.6; Damodaran: dauerhafte Überrendite höchstens 4–5 %-Punkte |
| `BETA_STABLE` | 1,0 | Beta in der stabilen Phase | WI Kap. 3.4: reife Unternehmen nähern sich dem Marktrisiko |
| `SIGNAL_THRESHOLD` | 0,20 | Grenze der Indikation „Kaufen“ / „Nicht kaufen“ | WI Tab. 6.3 |
| `MAX_START_GROWTH` | 0,15 | Obergrenze des Startwachstums | Annahme dieser Arbeit; seit 2.0.0 nur noch Sicherheitsnetz |
| `MIN_STABLE_GROWTH` | 0,0 | Untergrenze des Dauerwachstums | Annahme dieser Arbeit: kein ewiges Schrumpfen eines S&P-500-Unternehmens |
| `NORMALIZATION_YEARS` | 5 | Jahre für das normalisierte Basisjahr | Damodaran: fünf bis zehn Jahre; WI 9.5.6 |
| `MIN_NORMALIZATION_YEARS` | 3 | Mindestzahl Jahre, sonst einzelnes Basisjahr | Annahme: Mittelwert aus zwei Jahren wäre kaum stabiler |
| `RD_LIFE_YEARS` | 5 | Nutzungsdauer der F&E, wenn die Branche unbekannt ist oder im Profil fehlt | Standardwert; sonst je Branche nach Damodaran (`app/domain/rd_life.py`, Abschnitt 13) |
| `MARKETING_LIFE_YEARS` | 3 | Nutzungsdauer des Marketings (2.8.0), wie die Forschung linear abgeschrieben | eigene Annahme; Damodaran nennt dafür keine Tabelle |
| `COST_GLIDE_FROM` | 5 | bis Jahr 5 gilt der heutige WACC, danach gleitet er in fünf Schritten auf den stabilen (2.8.0) | Damodaran |
| `US_TAX_RATES` | 21 % ab 2018, 35 % davor | gesetzlicher Körperschaftsteuersatz des Bundes | Tax Cuts and Jobs Act 2017; Steuern der Bundesstaaten nicht enthalten |
| `REPORT_DELAY_DAYS` | 45 | Ersatzregel für die Veröffentlichung eines Quartals | SEC-Frist 10-Q: 40 Tage |
| `return_floor` | an (2.5) | stabile Kapital- bzw. Eigenkapitalrendite mindestens die Kapitalkosten der stabilen Phase | Damodaran: auf Dauer keine Rendite unter den Kapitalkosten |
| `NEGATIVE_EQUITY` | – (2.8.3) | ist der Eigenkapitalwert ≤ 0, gilt der faire Wert 0 $ (Abweichung −100 %); bis 2.8.2 Abbruch | begrenzte Haftung: eine Aktie ist nie weniger als 0 wert; Damodaran setzt den Wert auf 0 |
| `lease_interest` | – (2.5.5) | Zinsanteil des Leasings = Leasingschulden × Fremdkapitalzins vor Steuern | Damodaran; Zinssatz der Leasingverträge unbekannt, daher der Zins aus dem Rating |

### Zyklische Unternehmen (`app/domain/cycle.py`, Modell 2.5)

| Konstante | Wert | Bedeutung | Begründung |
|---|---|---|---|
| `CYCLE_YEARS` | 10 | Jahre eines ganzen Zyklus für Marge, Rendite, Reinvestitionsquote und Umsatz-Beta | Damodaran: sieben bis zehn Jahre |
| `MIN_CYCLE_YEARS` | 7 | Mindestzahl Jahre, sonst keine Zyklusbereinigung | kürzer ist kein ganzer Zyklus |
| `CYCLICAL_REVENUE_BETA` | 2,5 | zyklisch ab diesem Umsatz-Beta | Annahme dieser Arbeit, an 917 Unternehmen geprüft: trennt Öl und Gas (5–10), Stahl (5), Airlines (5) von Apple (rund 1) und Wachstumsunternehmen (nahe 0); rund 15 % der Unternehmen |
| `MIN_CORRELATION` | 0,5 | Mindestkorrelation zwischen Umsatz- und Konjunkturwachstum | Der Umsatz muss der Konjunktur folgen, nicht nur schwanken (Tesla: Beta 3,9, Korrelation 0,47 – nicht zyklisch) |
| `CYCLE_TRANSITION_YEARS` | 3 | Jahre, in denen die Marge auf den Median läuft | Ein Boom oder eine Krise endet nicht sofort |
| `MIN_MARKET_COMPANIES` | 50 | Mindestzahl Unternehmen je Jahr in der Konjunkturreihe (`pipeline/inputs.py`) | sonst endet die Reihe in diesem Jahr |

### Daten zum Stichtag (`app/pipeline/inputs.py`)

| Konstante | Wert | Bedeutung |
|---|---|---|
| `MIN_FILING_LAG_DAYS` | 10 | Einreichungsdatum früher als 10 Tage nach Quartalsende gilt als unplausibel → Ersatzregel |
| `SPARE_QUARTERS` | 3 | so viele zusätzliche Quartale werden geladen, weil die neuesten am Stichtag noch nicht eingereicht sein können |
| `INCOME_QUARTERS` | 60 | GuV-Quartale je Bewertung: 5 Jahre Normalisierung + bis zu 10 Jahre F&E-Historie davor (`RD_LIFE_MAX`) |
| `MAX_PRICE_AGE_DAYS` | 10 | ältester zulässiger Kurs vor dem Stichtag |
| `MIN_PEERS` | 5 | Mindestzahl Vergleichsunternehmen für den Branchenmedian der FK-Quote |
| `MARKET_INDEX` | `^GSPC` | Marktportfolio für Beta und Rückblick |
| `LEASE_FIELD` | `capitalLeaseObligations` | Leasingschulden (2.5.5), aus der Bilanz ein Jahr vor dem letzten Quartal; in `totalDebt` bereits enthalten |
| `MARKETING_FIELD` | `sellingAndMarketingExpenses` | Marketingaufwand (2.8.0); nur bei rund einem Drittel der Unternehmen getrennt ausgewiesen, enthält auch Vertriebskosten |
| `CAPITALIZE_MARKETING` | an | Schalter: aus = Marketing wie bisher laufende Kosten (für Gegenproben); Marketing zählt nur, wenn FMP es über Nutzungsdauer + Normalisierungsjahre (3 + 5 = 8 Jahre) durchgehend positiv ausweist (2.8.1, 2.8.2) |
| `CASH_CORRECTED_BETA` | an | Schalter: Beta der Vergleichsunternehmen zusätzlich um die Kasse bereinigen (2.8.0) |
| `MAX_CASH_RATIO` | 0,9 | Vergleichsunternehmen mit Kasse ÷ Unternehmenswert ab hier entfallen im Beta |

### Nutzungsdauer der F&E (`app/domain/rd_life.py`)

| Konstante | Inhalt | Bedeutung |
|---|---|---|
| `DAMODARAN_RD_LIFE` | 98 Branchen | Damodarans Tabelle aus R&DConv.xls: Branche → 2, 3, 5 oder 10 Jahre |
| `DAMODARAN_RD_GROUPS` | 6 Grobgruppen | für FMP-Branchen ohne passende Einzelbranche |
| `FMP_TO_DAMODARAN` | 141 FMP-Branchen | eigene Zuordnung (Abschnitt 13) |
| `RD_LIFE_MAX` | 10 | längste Nutzungsdauer; bestimmt, wie viele Jahre F&E-Aufwand geladen werden |

### Beta (`app/domain/beta.py`)

| Konstante | Wert | Bedeutung |
|---|---|---|
| `BETA_MONTHS` | 60 | Monatsrenditen in der Regression (Damodaran: zwei bis fünf Jahre) |
| `BETA_MIN_MONTHS` | 36 | weniger Monate → keine Regression, Beta aus dem FMP-Profil |
| `BOTTOM_UP_MIN_PEERS` | 5 | Mindestzahl Vergleichsunternehmen mit Beta: erst Branche, dann Sektor, sonst eigenes Beta |

Seit 2.8.0 (`peer_betas` in `inputs.py`): unverschuldetes Beta ÷ (1 − Kasse ÷ (Börsenwert + Schulden)); die Kasse (Kasse und kurzfristige Wertpapiere)
kommt aus derselben Bilanz und demselben Kurs wie die FK-Quote. Gilt für alle Gruppen außer Banken und Versicherern.

### Investment-Check (`app/domain/scorecard.py`, `app/pipeline/check.py`)

| Konstante | Wert | Bedeutung |
|---|---|---|
| `SIGNAL_LIMIT` | 0,20 | Ampel Bewertung (gleiche Grenze wie die Indikation) |
| `GROWTH_MARGIN` | 0,02 | Umsatzwachstum muss das Dauerwachstum um 2 %-Punkte übertreffen |
| `RETURN_MARGIN` | 0,02 | Kapitalrendite muss die Kapitalkosten um 2 %-Punkte übertreffen |
| `PAYOUT_TOLERANCE` | 1,25 | Ausschüttung bis 125 % des Free Cashflows noch gelb |
| `YEARS` | 10 | Geschäftsjahre in den Diagrammen |
| `FILING_WINDOW` | 75 Tage | Kapitalkosten eines Geschäftsjahres: letzte gespeicherte Bewertung bis 75 Tage nach Jahresende |

### Bewertungsübersicht (`app/pipeline/screener.py`)

| Konstante | Wert | Bedeutung |
|---|---|---|
| `SERIES` | `"uebersicht"` | Kennzeichen der gespeicherten Bewertungen |
| Grenzen | ±20 % (`SIGNAL_THRESHOLD`) | Einteilung wie die Indikation des Modells (WI Tab. 6.3) |

---

## 3 Stichtagsregeln

Leitregel: **Eine Bewertung zum Stichtag verwendet für jede Größe den neuesten Stand, der an diesem Tag
öffentlich bekannt war.** Spätere Werte werden nicht weggelassen, sondern durch den zuletzt bekannten Stand
ersetzt.

| Größe | Regel | Umsetzung |
|---|---|---|
| Quartalsberichte | bekannt ab dem Einreichungsdatum bei der SEC (`filing_date`, im Rohdatensatz `fillingDate`) | `known_at`, `known_quarters` |
| … ohne oder mit unplausiblem Datum | bekannt ab Quartalsende + 45 Tage | `known_at` |
| Cashflow und Bilanz | bis zum selben Quartal wie die GuV, da alle drei im selben Bericht stehen | `load_statements` |
| Aktienkurs | letzter Schlusskurs am oder vor dem Stichtag, höchstens 10 Tage alt | `load_market` |
| Risikoloser Zins | DGS10 am oder vor dem Stichtag | `load_market` |
| Marktrisikoprämie | Wert des **Vorjahres** (Wert „Jahr X“ = Stand 31.12.X, erscheint im Januar X+1) | `load_market` |
| Bonitätstabelle (ICR) | Fassung des Stichtagsjahres | `collect_fcff_inputs` |
| Beta | Bottom-up: Median der Betas der Vergleichsgruppe; jedes Beta eine Regression über die 60 vollständigen Monate vor dem Monat des Stichtags; Verschuldung (Schulden zum Börsenwert) am Stichtag | `estimate_beta`, `beta_from_returns`, `bottom_up_beta` |
| Vergleichsunternehmen | Mitglieder des S&P 500 am Stichtag (Aufnahmen und Entfernungen) | `members_at`, `sector_median_debt_ratio`, `bottom_up_beta` |
| Verlauf | ein Stichtag je Quartal: der Tag, an dem der Bericht eingereicht wurde | `history_dates` |

**Bewusste Ausnahme:** Der systematische Rückblick (Abschnitt 12) verwendet Kurse **nach** den Stichtagen, denn
er prüft gerade, wie sich die Aktie danach entwickelt hat. Er beeinflusst keine Bewertung.

**Konjunkturreihe (2.5):** Das Umsatz-Beta vergleicht mit dem mittleren Umsatzwachstum aller S&P-500-Mitglieder
am Stichtag; auch dafür zählen nur Quartale, die am Stichtag eingereicht waren (`market_revenue_growth`).

**Nicht stichtagsgenau** (Grenzen, siehe README Kap. 6): Sektor und Branche aus dem heutigen Profil (Branche
bestimmt die Nutzungsdauer der F&E); FMP liefert jeweils
die neueste Fassung eines Berichts, nicht die am Stichtag veröffentlichte; Profil-Beta als Ersatz ist ein
heutiger Wert.

---

## 4 Datenaufbereitung

**Vorzeichen.** FMP weist Ausgaben negativ aus. Investitionen (`capitalExpenditure`), Veränderung des Working
Capital (`changeInWorkingCapital`) und gezahlte Dividenden (`dividendsPaid`) werden beim Einlesen umgedreht,
sodass „Ausgabe bzw. Zunahme = positiv“ gilt (`fcff_from_statements`, WI Kap. 3.1 Punkt 10).

**Vom Quartal zum Jahr** (`domain/fiscal_year.py`):

- Stromgrößen (GuV, Cashflow): Summe von vier aufeinanderfolgenden Quartalen.
- Bestandsgrößen (Bilanz): Stand am Ende des letzten Quartals.
- Aktienanzahl (`weightedAverageShsOutDil`) und Kassenendbestand: Wert des letzten Quartals, nicht die Summe.
- Quoten und Ergebnis je Aktie werden nicht summiert.
- Fehlt ein Quartal oder passen die Abstände nicht, entsteht kein Jahreswert (`IncompleteYear`).

**Basisjahr (TTM).** Die letzten vier bekannten Quartale. Vorjahr: die vier davor. Bilanz des Vorjahres: das
Quartal ein Jahr vor dem letzten (für investiertes Kapital und Eigenkapitalrendite).

**Jahresblöcke für die Normalisierung** (`year_blocks`). Die bekannten Quartale werden vom neuesten aus
rückwärts in Blöcke zu je vier Quartalen zerlegt. Block 0 ist das Basisjahr. Je Block werden GuV, Cashflow und
die Bilanz unmittelbar vor Beginn des Blocks gebraucht; fehlt etwas, wird dieser Block übersprungen. Bei der
ersten Lücke in der GuV endet die Zerlegung. Die Blöcke folgen den letzten 20 Quartalen, nicht den
Geschäftsjahren: Bei einem Stichtag im Oktober reicht ein Block z. B. von 09/2023 bis 06/2024.

**F&E-Historie.** Für jeden Block der F&E-Aufwand (`researchAndDevelopmentExpenses`), bis zu 15 Jahre zurück
(5 Jahre Normalisierung + bis zu 10 Jahre Nutzungsdauer). Fehlende ältere Jahre zählen als 0; das unterschätzt
das Forschungsvermögen bei kurzer Historie, die Anwendung gibt dann einen Hinweis aus.

**Nutzungsdauer der F&E je Branche (seit 2.1.0).** Wie lange Forschung abgeschrieben wird, richtet sich nach der
Branche im FMP-Profil (Feld `industry`). Grundlage ist Damodarans Tabelle im Arbeitsblatt
[R&DConv.xls](https://pages.stern.nyu.edu/~adamodar/pc/R&DConv.xls): 98 Branchen mit 2, 3, 5 oder 10 Jahren.
Damodarans Branchennamen stammen aus Value Line und stimmen nicht mit denen von FMP überein; die Zuordnung der
141 FMP-Branchen ist deshalb eine eigene Entscheidung dieser Arbeit (vollständig in Abschnitt 13). Wo keine
Einzelbranche passt, wird eine von Damodarans sechs Grobgruppen verwendet (z. B. „Non-technological Service“,
2 Jahre). Unbekannte Branche oder Profil ohne Branche (530 der 1.612 Profile, meist ausgeschiedene Unternehmen):
Standardwert 5 Jahre. Die Tabelle hat kein Datum und gilt für alle Stichtage gleich. Die Nutzungsdauer gilt
überall, wo F&E kapitalisiert wird: Bewertung, Normalisierung, Branchenvergleich und Investment-Check.

**Ausschüttung.** Dividenden + Netto-Aktienrückkäufe; Rückkäufe zählen nur, soweit sie die Ausgabe neuer Aktien
übersteigen (`shareholder_payout`, `net_share_repurchases`).

---

### Datenkorrekturen am Datenstand 09/2026

**Datenkorrektur Paramount (15.12.2026):** Im Datenstand 09/2026 trug das Kürzel PARA die Zahlen von Banzai International (das Kürzel wurde nach der Fusion mit Skydance neu vergeben). Paramount wurde dadurch mit falschen Kursen (670 <span>$</span> statt 10,52 <span>$</span> am 16.10.2024) und Verlusten bewertet oder brach ab. Die fünf betroffenen Dateien (Berichte, Profil, Kurse) stammen jetzt aus dem Datenstand 01/2026 (Sicherung der Originale in `datensicherung_2026-12-15`), ebenso das Profil von Staples (SPLS, vorher ein Fondsprofil). Paramount wird am 16.10.2024 bewertet (21 <span>$</span> bei 10,52 <span>$</span> Kurs; vorübergehender Verlust, Typ Declining). Die Kurse enden damit am 08.08.2025.

**Weitere Datenprüfung (15.12.2026).** Der Datenstand 09/2026 wurde mit dem von 01/2026 verglichen (Kurse, Aktienzahlen, Profile):

- *Aktiensplits* (z. B. Booking 25:1, KLA 10:1, Amcor 1:5, DuPont 1:3) sind in Kursen und Aktienzahlen gegenläufig
  angepasst; Börsenwert und Kurs je Aktie stimmen. Kein Handlungsbedarf.
- *Abspaltungen*: Bei Becton Dickinson (BDX, Kurse × 0,786) und FedEx (FDX, × 0,805) sind die Kurse rückwirkend
  gekürzt, die Aktienzahlen aber nicht. Der Börsenwert wäre dadurch um rund 20 % zu niedrig, der faire Wert je Aktie
  passte nicht zum Kurs. Die Kursdateien beider Firmen stammen deshalb aus dem Datenstand 01/2026 (nicht angepasst;
  sie enden am 09.01.2026, Bewertungen nach diesem Tag sind für BDX und FDX nicht möglich). Der Rückblick endet vorher.
- *Kürzel, die heute anderen Firmen gehören*: MON (Monsanto), STI (SunTrust), XL (XL Group), LIFE (Life Technologies),
  APC (Anadarko, vermischt mit einer neuen Firma) und PCL (Plum Creek) liefern in beiden Datenständen die Zahlen
  anderer, später gelisteter Firmen oder nur Fondsdaten. Diese ehemaligen Mitglieder lassen sich nicht bewerten (kein
  Kurs oder keine Berichte zu ihrer Zeit im Index). Sie fehlen im Rückblick, es entstehen keine falschen Werte;
  die Auswahl ist leicht verzerrt zugunsten der bis heute gelisteten Firmen (Survivorship-Bias, gering: sechs
  Firmen in zehn Jahren). Eine Korrektur ist ohne zusätzliche Datenquelle nicht möglich.

## 5 Rechenweg FCFF

Umsetzung: `value_fcff` in `domain/valuation.py`. Jeder Schritt erscheint mit Zahlen auf der Seite Rechenweg.

| Schritt | Formel | WI |
|---|---|---|
| Steuersatz $t$ | Steueraufwand ÷ Ergebnis vor Steuern, begrenzt auf 0–99 % | (3.3) |
| Zinsanteil Leasing | Leasingschulden (Vorjahr) × ($r_f$ + Aufschlag); bei normalisierter Marge Aufschlag aus der Zinsdeckung mit normalem EBIT | – (2.5.5) |
| EBIT inkl. Leasing | EBIT + Zinsanteil Leasing; Zinsdeckung und Rating bleiben beim ausgewiesenen EBIT | – (2.5.5) |
| EBIT nach Steuern | EBIT inkl. Leasing × (1 − $t$) | (3.3) |
| Netto-Reinvestition | CapEx − Abschreibungen + ΔWorking Capital | Tab. 5.2 |
| FCFF | EBIT nach Steuern − Netto-Reinvestition | (3.6) |
| Netto-Investition Forschung | F&E-Aufwand − Abschreibung der kapitalisierten F&E | – (2.0.0) |
| Netto-Investition Marketing | Marketingaufwand − Abschreibung des kapitalisierten Marketings (3 Jahre); 0, wo FMP es nicht lückenlos positiv ausweist; geht wie die Forschung in Gewinn und Reinvestition ein | – (2.8.0 bis 2.8.2) |
| Forschungsvermögen | $\sum_{k=0}^{n-1} R_{-k}\,(n-k)/n$ mit $R_{-k}$ = F&E-Aufwand vor $k$ Jahren | – (2.0.0) |
| Investiertes Kapital | Eigenkapital + Schulden − Kasse (Vorjahr) + Forschungsvermögen (Vorjahr) + Marketingvermögen (Vorjahr, 2.8.0) | (3.5) |
| Kapitalrendite (ROC) | (EBIT nach Steuern + Netto-Investition Forschung) ÷ investiertes Kapital | (3.1) |
| Kapitalrendite bei Kapital ≤ 0 | (EBIT nach Steuern + Netto-Investition Forschung) ÷ Umsatz × Median(Umsatz ÷ Kapital) der Branche | – (2.4.0) |
| Reinvestitionsquote | (Netto-Reinvestition + Netto-Investition Forschung) ÷ Gewinn wie in der Zeile darüber | (3.4) |
| Normalisierung | ROC = Σ Gewinn ÷ Σ Kapital, Reinvestitionsquote = Σ Reinvestition ÷ Σ Gewinn über bis zu 5 Jahre; Gewinn je Jahr inkl. Zinsanteil Leasing × (1 − $t_{\text{gesetzlich}}$) (2.5.5) | – (2.0.0) |
| Startwachstum | Reinvestitionsquote × ROC, höchstens 15 % | (3.2) |
| Beta (bottom-up) | Median der um Verschuldung und Kasse bereinigten Betas der Vergleichsgruppe (unverschuldetes Beta ÷ (1 − Kasse ÷ Unternehmenswert), seit 2.8.0) × $(1 + (1-t_{\text{gesetzlich}})\,D/E)$ | – (2.3.0, 2.8.0) |
| Eigenkapitalkosten | $r_f + \beta \cdot \text{ERP}$ | (3.12) |
| Rating, Aufschlag | Zinsdeckung EBIT ÷ Zinsaufwand → Klasse der ICR-Tabelle | (3.14) |
| Fremdkapitalkosten | $(r_f + \text{Aufschlag}) \cdot (1 - t_{\text{gesetzlich}})$ | (3.13) |
| WACC | Gewichte aus Börsenwert und Schulden | (2.4), (3.15), (3.16) |
| Dauerwachstum | $\max(0,\ r_f)$ seit 2.8.0 (Schalter `stable_growth_is_rf`); WI-Rechenweg und bis 2.7.1: $\max(0,\ \min(r_f,\ g_{\text{start}}))$ | (3.18), geändert (2.8.0) |
| ROC stabil | $\min(\text{ROC},\ \text{WACC}_{\text{stabil}} + 5\,\%)$; im WI-Rechenweg mit dem heutigen WACC | (3.17), angepasst (2.2.0) |
| Reinvestitionsquote stabil | Dauerwachstum ÷ ROC stabil | (3.19) |
| WACC stabil | $\beta = 1$, FK-Quote = Branchenmedian | (3.20) |
| Projektion je Jahr | Umsatz wächst mit dem Wachstum des Jahres; FCFF = Umsatz × (EBIT-Marge × (1 − Steuersatz des Jahres) + F&E-Marge) × (1 − Reinvestitionsquote des Jahres) | Tab. 5.3 |
| Konvergenz | Wachstum, Reinvestitionsquote und Steuersatz laufen linear in zehn Schritten vom Start- zum Zielwert | (5.1) |
| Abzinsfaktor | WI-Rechenweg: $(1+\text{WACC})^t$. Seit 2.8.0 (Schalter `glide_cost_of_capital`): Produkt der Jahresfaktoren; der Satz ist bis Jahr 5 der WACC und gleitet danach in fünf gleichen Schritten auf den WACC stabil | (3.25), geändert (2.8.0) |
| Terminal Value | FCFF$_{11}$ ÷ (WACC stabil − Dauerwachstum), abgezinst mit dem Abzinsfaktor des Jahres 10 (WI-Rechenweg: $(1+\text{WACC})^{10}$) | (3.24) |
| Unternehmenswert | Barwerte Jahre 1–10 + Barwert Terminal Value | (3.25) |
| Eigenkapitalwert | Unternehmenswert + Kasse + kurz- und langfristige Wertpapiere − Schulden (inkl. Leasing) − Minderheitsanteile − Vorzugsaktien | (3.26), ergänzt (2.5.5) |
| Wert je Aktie | Eigenkapitalwert ÷ verwässerte Aktienanzahl | – |

**Einheitliche Marge.** Die EBIT-Marge und die F&E-Marge des Basisjahres gelten unverändert für alle zehn Jahre
(WI Kap. 5.1.3). Die F&E-Kapitalisierung (und seit 2.8.0 die des Marketings) ändert den FCFF nicht, nur Kapitalrendite,
Reinvestitionsquote und damit das Wachstum.

---

## 6 Rechenweg FCFE

Umsetzung: `value_fcfe`. Banken haben keine klar abgrenzbare Reinvestition und kein sinnvolles investiertes
Kapital; das Modell arbeitet deshalb mit dem Eigenkapital (WI Kap. 8).

| Schritt | Formel | WI |
|---|---|---|
| Eigenkapitalrendite (ROE) | Jahresüberschuss ÷ Eigenkapital des Vorjahres | (3.8) |
| Ausschüttung = FCFE | Dividenden + Netto-Rückkäufe | (3.7) |
| Einbehaltener Gewinn | Jahresüberschuss − Ausschüttung | (3.9) |
| Reinvestitionsquote | einbehaltener Gewinn ÷ Jahresüberschuss | (3.10) |
| Normalisierung | ROE = Σ Jahresüberschuss ÷ Σ Eigenkapital, Quote = Σ einbehaltener Gewinn ÷ Σ Jahresüberschuss | – (2.0.0) |
| Startwachstum | Reinvestitionsquote × ROE, höchstens 15 % | – |
| Eigenkapitalkosten | $r_f + \beta \cdot \text{ERP}$, stabile Phase mit $\beta = 1$; $\beta$ = Median der Betas der Vergleichsgruppe, ohne Bereinigung um die Verschuldung (2.3.0) | (3.12) |
| ROE stabil | $\min(\text{ROE},\ \text{EK-Kosten stabil} + 5\,\%)$ | (3.22) |
| Reinvestitionsquote stabil | Dauerwachstum ÷ ROE stabil | (3.23) |
| Terminal Value, Wert je Aktie | FCFE$_{11}$ ÷ (EK-Kosten stabil − Dauerwachstum); Summe der Barwerte = Eigenkapitalwert; seit 2.8.0 wie im FCFF-Pfad Dauerwachstum = Zins und gleitende Abzinsung (Eigenkapitalkosten statt WACC) | Tab. 5.9 |

Durch die Normalisierung über fünf Jahre ist auch die in WI 9.5.6 geplante Normalisierung der Aktienrückkäufe
im FCFE-Pfad abgedeckt: Rückkäufe gehen über die Reinvestitionsquote als Fünf-Jahres-Summe ein.

---

## 7 Ersatzregeln und Abbruch

**Ersatzregeln.** Die Bewertung läuft weiter, der Rechenweg und die Hinweise unter dem Ergebnis nennen die Regel.

| Situation | Verhalten | Herkunft |
|---|---|---|
| Kein Einreichungsdatum oder unplausibel | Quartal gilt 45 Tage nach Quartalsende als bekannt | diese Arbeit |
| Kein Zinsaufwand ausgewiesen | Zinsertrag als Nenner der Zinsdeckung; fehlt auch dieser, beste Ratingklasse | WI Kap. 7.2 |
| Steuersatz außerhalb 0–99 % | auf 0–99 % begrenzt | WI |
| Verlustjahr in der Normalisierung | Steuersatz 0 statt Abbruch | diese Arbeit (2.0.0) |
| Zyklisch (Umsatz-Beta ≥ 2,5, Korrelation ≥ 0,5, Median der Marge > 0) | Marge läuft in 3 Jahren auf den Median über 10 Jahre; Rendite und Reinvestitionsquote als Median der Jahreswerte über 10 Jahre (Reinvestitionsquote nur aus Gewinnjahren) | Damodaran: Normalisierung über den Zyklus (2.5) |
| Vorübergehender Verlust (operative Marge ≤ 0, Median > 0) | wie zyklisch; im Verlustjahr Steuersatz 0, in der Projektion Übergang zum gesetzlichen Satz | Damodaran: normalisieren statt aussortieren (2.5) |
| Stabile Rendite unter den Kapitalkosten der stabilen Phase | auf die Kapitalkosten angehoben, Hinweis | Damodaran (2.5) |
| Weniger als 3 Jahre für die Normalisierung | einzelnes Basisjahr wie im WI-Projekt; ist dessen Wachstum nicht positiv, historisches Umsatz- bzw. Gewinnwachstum | WI Kap. 3.2 |
| Startwachstum über 15 % | auf 15 % begrenzt | diese Arbeit (1.x) |
| Dauerwachstum unter 0 % | auf 0 % angehoben | diese Arbeit (1.3.0) |
| Weniger als 36 Monatsrenditen | Beta aus dem FMP-Profil (heutiger Wert, gekennzeichnet) | diese Arbeit |
| Branche mit weniger als 5 Betas | Vergleichsgruppe = Sektor | diese Arbeit (2.3.0) |
| Auch Sektor mit weniger als 5 Betas | eigenes Beta statt Bottom-up-Beta, Hinweis | diese Arbeit (2.3.0) |
| Vergleichsunternehmen ohne 36 Monatsrenditen oder ohne FK-Quote | fällt aus der Vergleichsgruppe | diese Arbeit (2.3.0) |
| Weniger als 5 Vergleichsunternehmen | eigene FK-Quote statt Branchenmedian | diese Arbeit |
| Investiertes Kapital ≤ 0 | Kapitalrendite = eigene Marge × Median Umsatz ÷ Kapital der Branche; Reinvestitionsquote normalisiert wie sonst | diese Arbeit nach Damodaran „Sales to Capital“ (2.4.0) |
| … und weniger als 5 Werte in der Branche | Abbruch, bewusst kein Rückgriff auf den Sektor | diese Arbeit (2.4.0) |
| F&E-Historie kürzer als die Nutzungsdauer | fehlende Jahre zählen als 0, Hinweis | diese Arbeit (2.0.0) |
| Branche im Profil fehlt oder ist nicht zugeordnet | Nutzungsdauer der F&E 5 Jahre (`RD_LIFE_YEARS`), Quelle im Rechenweg | diese Arbeit (2.1.0) |
| Typ nicht „Mature“ oder „Financial“ | Standardparameter, Hinweis | WI Kap. 4 |

**Abbruch** (`ValuationError`, WI Kap. 6.2.3: Berechnung aussetzen statt eine sinnlose Zahl ausgeben):

- weniger als 8 GuV- oder 5 Bilanzquartale bekannt; GuV und Cashflow enden nicht im selben Quartal
- kein Kurs innerhalb von 10 Tagen vor dem Stichtag; Zins, ERP oder ICR-Tabelle fehlen
- kein Beta (weder Regression noch Profil)
- Ergebnis vor Steuern ≤ 0 im Basisjahr (Steuersatz nicht bestimmbar), außer bei normalisierter Marge
  (zyklisch oder vorübergehender Verlust, seit 2.5)
- EBIT nach Steuern ≤ 0 (FCFF-Pfad nicht anwendbar), außer bei normalisierter Marge mit brauchbaren Vorjahren
- investiertes Kapital ≤ 0 und weniger als 5 Unternehmen derselben Branche für Umsatz ÷ Kapital (seit 2.4.0;
  vorher Abbruch bei jedem Kapital ≤ 0)
- weder fundamentales noch historisches Wachstum bestimmbar
- WACC bzw. Eigenkapitalkosten der stabilen Phase ≤ Dauerwachstum (Terminal Value nicht definiert)

---

## 8 Abweichungen vom WI-Konzept

Der Abgleich mit den Rechenbeispielen des WI-Projekts (`python -m app.domain.check_valuation`, README 5.1)
rechnet mit den WI-Eingaben und **ohne** die Eingaben der Versionen 2.x. Er belegt, dass die Grundformeln dem
WI-Konzept entsprechen. Alle folgenden Abweichungen betreffen die Daten und die Verfeinerungen.

### 8.1 Stichtagsprinzip (Versionen 1.0.0 bis 1.1.0)

| Größe | WI-Projekt | Umsetzung | Grund |
|---|---|---|---|
| Basisjahr | letzte vier Quartale zum Zeitpunkt der Bearbeitung | letzte vier am Stichtag bekannte Quartale | kein Look-ahead |
| Marktrisikoprämie | Wert des Stichtagsjahres | Wert des Vorjahres | Wert des Stichtagsjahres erscheint erst im Folgejahr |
| Beta | FMP-Profil | eigene Regression, 60 Monate vor dem Stichtag | Profilwert ist ein heutiger Wert |
| FK-Quote stabile Phase | Branchenmedian | Median nur über die S&P-500-Mitglieder am Stichtag | Survivorship-Bias vermeiden |

Wirkung bei Apple zum 16.10.2024: 92,71 <span>$</span> (WI-Projekt) → 117,31 <span>$</span> (WI-Rechenweg mit Stichtagsdaten).

### 8.2 Ergänzungen dieser Arbeit (Versionen 1.x)

| Ergänzung | Version | Grund |
|---|---|---|
| Obergrenze Startwachstum 15 % | 1.x | Ausreißerjahre (Apple 2021: 26,8 % Startwachstum) |
| Genauere Aufteilung des Terminal Value | 1.2.0 | Darstellung im Dashboard |
| Untergrenze Dauerwachstum 0 % | 1.3.0 | Krisenjahre (JPMorgan 2020: −26,6 % Startwachstum) |

### 8.3 Verfeinerungen nach WI 9.5.6 (Versionen 2.0.0 und 2.2.0)

Das WI-Projekt nennt in Kap. 9.5.6 sechs Verfeinerungen, die für das Praxisprojekt vorgesehen sind:

| Geplante Verfeinerung | Stand | Umsetzung |
|---|---|---|
| Konvergenz von effektivem und marginalem Steuersatz | umgesetzt | Steuersatz läuft in zehn Schritten auf 21 % (vor 2018 35 %); Fremdkapitalkosten mit dem gesetzlichen Satz |
| Glättung von ROC, Reinvestitionsrate und Wachstum über mehrere Jahre | umgesetzt | Summen über fünf Jahre |
| Normalisierung der Aktienrückkäufe im FCFE-Pfad | umgesetzt | über die Normalisierung der Reinvestitionsquote |
| ROC-Deckelung auf Basis des WACC der stabilen Phase | umgesetzt (2.2.0) | WACC der stabilen Phase + 5 %-Punkte statt heutiger WACC; Schalter `roc_cap_on_stable_wacc`, damit der WI-Abgleich unverändert bleibt. Im FCFE-Pfad galt das schon vorher (Eigenkapitalkosten der stabilen Phase) |
| Länderspezifische Marktrisikoprämie und risikofreier Zins | Zins: nicht nötig; Länderrisiko: nicht umgesetzt | Zins: alle Cashflows in US-Dollar, daher US-Zins. Länderrisiko: hängt vom Ort der Geschäftstätigkeit ab, Umsätze je Region fehlen (Abschnitt 10) |
| Größenabhängige ICR-Tabelle | nicht nötig | nur Large Caps (so auch WI 9.5.4) |

### 8.4 Über das WI-Konzept hinaus (Versionen 2.0.0 bis 2.5.5)

| Änderung | WI-Projekt | Umsetzung | Grund |
|---|---|---|---|
| Kapitalisierung von Forschung und Entwicklung | als Grenze genannt, bewusst nicht umgesetzt (WI 9.4) | Nutzungsdauer je Branche 2–10 Jahre nach Damodaran (seit 2.1.0; in 2.0.0 einheitlich 5 Jahre) | Ohne sie ergäbe die Normalisierung bei Apple ein Wachstum von −0,25 % und einen fairen Wert von 76,39 <span>$</span> |
| Beta | FMP-Profil; seit 1.1.0 Regression der eigenen Aktie | Bottom-up-Beta der Branche bzw. des Sektors (2.3.0) | Standardfehler des Einzelbetas 0,1–0,2; Damodarans bevorzugtes Vorgehen |
| Kapital in der Bilanz ≤ 0 | Abbruch | Kapitalrendite = eigene Marge × Umsatz ÷ Kapital der Branche (2.4.0) | siehe unten |
| Zyklische Unternehmen | wie alle anderen, Marge des Basisjahres (WI 5.1.3, 9.5.1) | Umsatz-Beta; Marge, Rendite und Reinvestitionsquote als Median über 10 Jahre (2.5) | siehe unten |
| Vorübergehender Verlust | Abbruch | Normalisierung wie zyklisch (2.5) | Intel 2024: Marge −0,8 %, Median 26 % |
| Stabile Rendite | höchstens Kapitalkosten + 5 %-Punkte | zusätzlich mindestens die Kapitalkosten (2.5) | Rendite unter dem Dauerwachstum ergab einen negativen Terminal Value |
| Eigenkapitalwert ≤ 0 | – | Abbruch (2.5), seit 2.8.3 fairer Wert 0 $ (−100 %) | begrenzte Haftung; Damodaran setzt den Wert auf 0 |
| Leasing | – | Zinsanteil zurück zum EBIT (2.5.5) | Leasingschulden stehen bei FMP schon in den Schulden; ohne Anpassung doppelt gezählt |
| Minderheitsanteile, Vorzugsaktien | – | vom Eigenkapitalwert abgezogen (2.5.5) | gehören nicht den Stammaktionären |
| Stichtagsregel | – | Einreichungsdatum statt 45 Tage | Jahresberichte in 70,6 % der Fälle später als 45 Tage eingereicht |
| Rückblick | – | Kursänderung minus Änderung des S&P 500 | In guten Börsenjahren steigt fast jede Aktie |

**Kapital ≤ 0 (2.4.0).** Unternehmen, die über Jahre mehr Aktien zurückgekauft haben, als sie Eigenkapital
hatten (z. B. VeriSign, Booking), oder deren Kasse Eigenkapital und Schulden übersteigt (Fortinet), haben in der
Bilanz ein investiertes Kapital ≤ 0, obwohl sie hoch profitabel sind. Gewinn ÷ Kapital sagt dann nichts aus.
Damodaran schätzt den Kapitalbedarf in solchen Fällen über das Verhältnis von Umsatz zu Kapital („Sales to
Capital“) und nimmt dafür Branchenwerte. Übertragen auf das Modell: Die Kapitalrendite lässt sich zerlegen in
Marge × Umsatz ÷ Kapital. Die Marge (EBIT nach Steuern inkl. Forschung ÷ Umsatz) stammt aus der eigenen GuV und
ist sauber; nur Umsatz ÷ Kapital wird durch den Median der S&P-500-Mitglieder derselben Branche mit positivem
Kapital ersetzt (gleiche Kapitaldefinition wie in der Bewertung). Die Reinvestitionsquote bleibt die eigene
(normalisiert); die Deckelung der stabilen Rendite (2.2.0) gilt unverändert. Bewusst kein Rückgriff auf den
Sektor: Der Kapitalbedarf je Dollar Umsatz unterscheidet sich innerhalb eines Sektors stark (Cardinal Health als
Großhändler gegen Pharmahersteller ergäbe eine Kapitalrendite von 0,7 %). Unternehmen mit positivem Kapital –
also fast alle, darunter Apple und JPMorgan – rechnen genau wie in 2.3.0. Die Übertragung von „Sales to
Capital“ auf den Fall Kapital ≤ 0 ist eine eigene Ableitung, keine wörtliche Vorgabe Damodarans.

**Zyklische Unternehmen (2.5).** Auslöser war die Prüfung der Bewertungsübersicht zum 16.10.2024 mit Modell
2.4.0: Abweichungen von +423 % (NRG) und +418 % (APA) bis −1.521 % (United Airlines). Ursache waren in beiden
Richtungen Basisjahre mitten in einem Boom oder einer Krise. Umgesetzt in drei Schritten:

1. *Erkennen.* Zuerst geprüft und verworfen: (a) eine starke Schwankung der Marge (typische Abweichung vom Median
   ≥ 25 % des Medians) – sie traf auch Amazon, Salesforce, Netflix und Tesla, deren Marge einem Trend folgt;
   (b) eine feste Liste zyklischer Branchen nach Damodaran – sie passt nicht zum datengetriebenen Ansatz und stuft
   Tesla wie Ford ein. Umgesetzt (c): das Umsatz-Beta gegenüber der Konjunktur aus den eigenen Daten
   (Steigung der Regression des eigenen Umsatzwachstums auf das mittlere Umsatzwachstum aller Mitglieder, zehn
   Jahre), zyklisch ab 2,5 bei einer Korrelation ab 0,5.
2. *Marge.* Median der operativen Marge der letzten zehn Jahre statt der Marge der letzten vier Quartale; Übergang
   in drei Jahren. Der Median statt des Durchschnitts, weil einzelne Abschreibungsjahre (APA, DVN 2015) den
   Durchschnitt unter null drückten.
3. *Rendite und Reinvestition.* Mit Summen über fünf Jahre blieb United Airlines bei −1.578 %: Die Corona-Jahre
   drückten die Summe der Gewinne fast auf null (Rendite 1 %, Reinvestitionsquote 629 %). Summen über zehn Jahre
   halfen United, ließen aber NRG ins Negative fallen und hoben bei APA und DVN die Normalisierung ganz auf.
   Umgesetzt: Median der Jahreswerte über zehn Jahre (`cycle_base`).

Wirkung am 16.10.2024 (Bewertungsübersicht, 2.4.0 → 2.5.4): NRG +423 % → nicht mehr unter den Ausreißern,
APA +418 % → +49 %, United Airlines −1.521 % → +141 %; kein negativer fairer Wert mehr; 49 von 500 Mitgliedern
nicht bewertbar (davon 34 „Schulden übersteigen den Unternehmenswert“, README 3.9). Grenzen: README Kap. 6.

**Leasing, Minderheitsanteile und Vorzugsaktien (2.5.5).** Ein Abgleich der gesamten Rechenlogik mit Damodaran
(Dezember 2026) ergab zwei Lücken, die sich mit den vorhandenen Daten schließen ließen:

1. *Leasing.* Die bisherige Annahme „Operating Leases fehlen in den Daten“ (Abschnitt 10, bis 2.5.4) war falsch:
   `totalDebt` von FMP enthält die Leasingschulden bereits (McDonald's 06/2024: 52,0 Mrd. <span>$</span> Schulden, davon
   12,8 Mrd. <span>$</span> Leasing; ebenso Costco, Starbucks). Das Modell zog das Leasing also schon als Schuld ab, ließ die
   Leasingraten aber vollständig im EBIT – das Leasing zählte doppelt. Damodaran rechnet in diesem Fall den
   Zinsanteil aus den operativen Kosten heraus. Umsetzung: Leasingschulden zu Beginn des Basisjahres ×
   Fremdkapitalzins vor Steuern; dasselbe für jedes Vorjahr der Normalisierung (nach Steuern) und, mit dem
   heutigen Anteil am Umsatz, für die Zielmarge zyklischer Unternehmen (vor 2019 standen Operating Leases nicht
   in der Bilanz, die Margen der Vorjahre lassen sich nicht einzeln bereinigen). Im Verlustjahr mit
   normalisierter Marge kommt der Zins aus dem Rating mit normalem EBIT – mit dem Rating des Verlustjahres hätte
   Dollar Tree einen Leasingzins von rund 20 % erhalten und den fünffachen Wert. Manche Unternehmen (Apple) weisen
   die Leasingschulden nur im Jahresbericht aus; in den Quartalen fehlen sie dann in beiden Feldern. Weil das
   Leasing aus dem Quartal genau ein Jahr vor dem letzten stammt, also aus derselben Art von Bericht wie die
   Schulden, bleibt die Rechnung konsistent.
2. *Minderheitsanteile und Vorzugsaktien* (`minorityInterest`, `preferredStock`, letztes Quartal) werden vom
   Eigenkapitalwert abgezogen. Die bisherige Einschätzung „bei Großunternehmen meist von geringer Bedeutung“
   traf nicht zu: In einer Testrechnung mit 132 Unternehmen änderte sich der Wert bei 34, z. B. Sempra −52 %,
   NextEra −34 %, Emerson −31 %, Freeport −17 %, Occidental −15 % (Vorzugsaktien von Berkshire Hathaway).

Geprüft und nicht umgesetzt (dieselbe Testrechnung): Übernahmen als Reinvestition (eine einzelne Großübernahme
in fünf Jahren treibt das Wachstum: Amgen +270 %, Broadcom +141 %), Wachstum fünf Jahre halten statt ab Jahr 1
senken (WI-Vorgabe; ±30 % ohne erkennbaren Vorteil), Kapitalkosten in Jahr 6–10 auf die der stabilen Phase
gleiten lassen (Median −0,4 %, einzeln ±30 %; Ausblick).

Wirkung am 16.10.2024 (Bewertungsübersicht, 2.5.4 → 2.5.5): 452 statt 451 bewertet, 48 statt 49 nicht
bewertbar (davon 33 „Schulden übersteigen den Unternehmenswert“), Median der Abweichung −51,1 % statt −50,5 %;
Apple unverändert 120,23 <span>$</span>, JPMorgan (FCFE) unverändert.

Wirkung von 2.6.0 am 16.10.2024 (Bewertungsübersicht, 2.5.5 → 2.6.0, gleicher Datenstand): 455 statt 453 bewertet,
45 statt 47 nicht bewertbar; 29 Werte ändern sich um mehr als 1 %, 15 um mehr als 10 % (Visa 113 → 240 <span>$</span>, Mastercard
218 → 311 <span>$</span>, Moody's 243 → 135 <span>$</span>, S&P Global 100 → 109 <span>$</span>); MSCI und Constellation Energy werden bewertbar; Apple
(120,94 <span>$</span>) und JPMorgan (305,87 <span>$</span>) unverändert.

**Version 2.7.0 (15.12.2026): Dividendenmodell und Umsatzmethode.** Beide Regeln folgen dem Buch (Damodaran,
Little Book, Kap. 5 und 6); das Praxisprojekt darf hier vom WI-Konzept abweichen. Das Dashboard ist bis auf
Erklärtexte unverändert (Rechenweg: Abschnitt 2 und 4, Investment-Check: „Finanzielle Stabilität“); beide Wege
liefern dieselben Strukturen (`Valuation`, `ProjectionYear`).

*Regel 1, Versorger und REITs (Eigenkapitalpfad).* Auswahl nach der FMP-Branche, nicht nach dem Scheitern der
FCFF-Rechnung (sonst Auswahlverzerrung): Sektor Real Estate mit Branche „REIT - …“; Sektor Utilities mit „Regulated …“
oder „Diversified Utilities“. Nicht dabei: Independent Power Producers, Immobiliendienstleister. Rechnung wie bei den
Banken (`value_fcfe`: FCFE = Dividenden + Netto-Rückkäufe, Abzinsung mit den Eigenkapitalkosten), Typ „Dividend“. Eigene
Vergleichsgruppen „REITs“ und „Regulierte Versorger“. Beta: Median der unverschuldeten Betas der Gruppe, mit der
eigenen Verschuldung (Schulden ÷ Börsenwert) wieder aufgesetzt, anders als bei Banken. Wirkung am 16.10.2024: 465
statt 455 bewertet (470 mit 2.7.1, das Verlustjahre im Eigenkapitalpfad über den Durchschnitt der Vorjahre rechnet; 472 mit 2.8.x) (12 neu: ARE, BXP, CCI, D, DLR, DOC, DTE, EIX, IRM, NI, PCG, UDR; 2 verloren: Eversource,
SBA Communications), 42 Werte ändern sich um mehr als 1 %. Grenze: Der Jahresüberschuss der REITs ist durch
Abschreibungen gedrückt und bei manchen nicht höher als die Ausschüttung, dann ist das fundamentale Wachstum negativ
(Realty Income: Ausschüttung 2,4 Mrd. $, Endwert-FCFE 0,7 Mrd. $); FFO wird nicht verwendet.

*Regel 2, Wachstumsunternehmen (Umsatzmethode).* Auslöser: nachhaltiges Umsatzwachstum p. a. über 20 %, gemessen als
das kleinere der Wachstumsraten über 3 und über 5 Jahre (Jahresblöcke aus vier Quartalen); mindestens 6 Jahre Daten;
nicht zyklisch (keine Zielmarge aus Abschnitt 8.4). Der Test mit nur 3 Jahren erfasste Erholer nach Corona und
Energiewerte (Werte bis +2.000 %) und wurde verworfen. Rechnung: Umsatzwachstum = nachhaltiges Wachstum, höchstens 30 %,
fünf Jahre lang, dann linear auf das Dauerwachstum; EBIT-Marge linear in fünf Jahren auf die Zielmarge (Median der
EBIT-Marge der S&P-500-Mitglieder derselben Branche am Stichtag, bei weniger als 5 Werten des Sektors, ohne das
Unternehmen selbst; nie unter der heutigen Marge); Reinvestition = Umsatzzuwachs ÷ Umsatz je Kapital der Branche (mit
Sektor-Ersatz, anders als in 2.4); Steuersatz läuft zum gesetzlichen, im Verlustjahr 0; Verlustjahre sind bewertbar
(Typ „Young Growth“). Die Kapitalrendite in Jahr 10 (Gewinn ÷ fortgeschriebenes Kapital) bestimmt, begrenzt wie bisher,
die stabile Phase. Wirkung am 16.10.2024: 14 Werte ändern sich um mehr als 1 % (u. a. Palo Alto −87 % → −34 %, Nvidia
−62 % → −2 %, ServiceNow −80 % → −39 %, Tesla −68 % → +22 %). Netflix und Palantir werden nicht erfasst.
Stabilität: Bei Grenzfällen wechselt die Methode; von 92 Sprüngen über 25 % in zwölf Wachstumsunternehmen
(2017–2024) liegen 23 an einem Wechsel, und für einzelne Unternehmen nimmt die Zahl der Sprünge zu (Epam 2 → 7).
Eine Schwelle von 15 % statt 20 % erzeugte mehr Wechsel. Sensitivität (Abschnitt 12.1): Schwelle 15/20/25 %, Obergrenze 20/30/40 % und 3/5/7 Jahre volles Wachstum ändern die
Rangkorrelation des Rückblicks nicht (−0,004 bis −0,005); die Parameter bestimmen nur, welche und wie viele Unternehmen
die Umsatzmethode bekommen. Es gibt keine Hysterese und keine Mischung; beides wäre
ein möglicher nächster Schritt. Die Zahlen der Regeln (Schwellen, Obergrenzen, Zeiträume) sind Entscheidungen dieses Projekts für den automatischen
Betrieb, keine Vorgaben von Damodaran, der sie je Unternehmen von Hand setzt. Funds from Operations (FFO) für REITs
werden nicht verwendet, weil sich nicht belegen ließ, dass Damodaran sie so einsetzt. Beide Regeln verbessern die Nähe zum Buch und die Abdeckung, nicht die Vorhersage
(Rückblick: Rangkorrelation −0,01).

### 8.5 Wirkung (Apple zum 16.10.2024)

| Rechenweg | Startwachstum | Fairer Wert |
|---|---|---|
| WI-Rechenweg mit Stichtagsdaten | 4,63 % | 117,31 <span>$</span> |
| nur gesetzlicher Steuersatz | 4,63 % | 111,78 <span>$</span> |
| nur Normalisierung | −0,25 % | 76,39 <span>$</span> |
| nur F&E | 7,27 % | 138,21 <span>$</span> |
| Normalisierung + F&E | 3,98 % | 123,25 <span>$</span> |
| **Modell 2.0.0** | **3,98 %** | **117,93 <span>$</span>** |
| **Modell 2.1.0** | **3,98 %** | **117,93 <span>$</span>** |
| **Modell 2.2.0** | **3,98 %** | **114,64 <span>$</span>** |
| **Modell 2.3.0** | **3,98 %** | **120,23 <span>$</span>** |
| Modell 2.4.0 bis 2.5.5 | 3,98 % | 120,23 <span>$</span> (unverändert) |
| Modell 2.6.0 bis 2.7.1 | 3,98 % | 120,94 <span>$</span> |
| + Dauerwachstum = Zins (2.8.0) | 3,98 % | 121,47 <span>$</span> |
| + gleitende Kapitalkosten (2.8.0) | 3,98 % | 122,67 <span>$</span> |
| **Modell 2.8.2** (+ Beta um die Kasse bereinigt; Marketing ändert bei Apple nichts) | **3,98 %** | **121,06 <span>$</span>** |

Version 2.1.0 ändert bei Apple nichts: Die Branche „Consumer Electronics“ ist Damodarans „Electronics“ mit
5 Jahren zugeordnet, also derselben Dauer wie zuvor. JPMorgan wird im FCFE-Pfad ohne F&E bewertet. Die Wirkung
zeigt sich bei anderen Branchen, z. B. beim Forschungsvermögen des Vorjahres zum 30.06.2024: Microsoft
(Software, 3 Jahre) 50,4 statt 70,3 Mrd. <span>$</span>, Merck (Pharma, 10 Jahre) 74,7 statt 49,7 Mrd. <span>$</span>.

Version 2.2.0 senkt bei Apple die stabile Kapitalrendite, weil sie am niedrigeren WACC der stabilen Phase
gemessen wird; die stabile Reinvestitionsquote steigt, der Terminal Value sinkt (−2,8 %). JPMorgan bleibt bei
302,34 <span>$</span>, Apple zum 16.10.2016: 38,05 <span>$</span> (2.1.0: 38,32 <span>$</span>).

Version 2.3.0 ersetzt Apples eigenes Beta (1,24) durch das Bottom-up-Beta des Sektors Technology, denn die
Branche „Consumer Electronics“ hat nur ein Mitglied. Der WACC sinkt von 9,6 % auf 8,9 %, der faire Wert steigt
auf 120,23 <span>$</span> (+4,9 %). Zum 16.10.2016 wirkt es umgekehrt: Apples eigenes Beta lag unter dem der Branche, der
WACC steigt von 8,4 % auf 8,8 %, der Wert sinkt von 38,05 <span>$</span> auf 37,05 <span>$</span>. JPMorgan: Eigenkapitalkosten 9,1 %
→ 8,9 %, fairer Wert 302,34 <span>$</span> → 305,87 <span>$</span>.

Im Verlauf 2016–2024 (36 Stichtage) sinkt die Zahl der Änderungen des fairen Werts um mehr als 25 % von einem
Quartal zum nächsten bei Apple von 11 auf 1, bei JPMorgan von 11 auf 4. Ob das Modell dadurch treffsicherer
ist, ist nicht untersucht.

---

## 9 Investment-Check und Bewertungsübersicht

Umsetzung: `domain/scorecard.py` (Ampeln, Urteil), `pipeline/check.py` (Kennzahlen je Geschäftsjahr).
Alle Grenzen sind Annahmen dieser Arbeit, nicht empirisch kalibriert.

| Kriterium | Kennzahl | Grün | Rot | Grau |
|---|---|---|---|---|
| Bewertung | Abweichung fairer Wert zum Kurs | ≥ +20 % | < −20 % | – |
| Wachstum | Umsatz- und Cashflow-CAGR über bis zu 5 Geschäftsjahre | Umsatz ≥ Dauerwachstum + 2 %-Pkt. und Cashflow ≥ Dauerwachstum | Umsatz schrumpft | CAGR nicht bestimmbar |
| Profitabilität | ROC (Banken: ROE) der letzten 12 Monate gegen WACC (Banken: EK-Kosten) | ≥ Kosten + 2 %-Pkt. | < Kosten | Rendite fehlt |
| Stabilität | synthetisches Rating | A− oder besser | schlechter als BBB | Banken; Rating unbekannt |
| Ausschüttung | Summe Ausschüttung gegen Summe Free Cashflow (Banken: Jahresüberschuss), letzte 5 Geschäftsjahre | ≤ 100 % | > 125 % oder Cashflow ≤ 0 | – |
| Branche | Anteil der Kennzahlen über dem Branchenmedian | ≥ 60 % | < 40 % | weniger als 5 Vergleichswerte je Kennzahl |

Dazwischen ist die Ampel gelb.

### 9.1 Begründung der Grenzen

Nicht jede Grenze ist gleich gut begründet. Die folgende Übersicht trennt, was aus der Theorie oder einem
Marktstandard folgt, von dem, was eine Annahme dieser Arbeit ist.

| Kriterium | Grenze | Woher sie kommt | Art |
|---|---|---|---|
| Bewertung | ±20 % | Vierstufige Indikation aus WI Tab. 6.3. Die 20 % sind eine Sicherheitsmarge: Erst ab diesem Abstand ist ein Unterschied zwischen Wert und Preis groß genug, um Schätzfehler im Modell aufzufangen. | WI-Vorgabe |
| Wachstum: rot | Umsatz schrumpft | Ein schrumpfender Umsatz widerspricht der Annahme der Fortführung, auf der das ganze Modell beruht. | Theorie |
| Wachstum: grün | Umsatz ≥ Dauerwachstum + 2 %-Punkte, Cashflow ≥ Dauerwachstum | Das Dauerwachstum steht im Modell für das Wachstum der Gesamtwirtschaft. Grün heißt: Das Unternehmen wächst spürbar schneller als die Wirtschaft, und der Cashflow wächst mit (Wachstum ohne Cashflow schafft keinen Wert). Die 2 %-Punkte sind gesetzt. | Annahme |
| Profitabilität: rot | ROC < WACC | Liegt die Rendite unter den Kapitalkosten, vernichtet jeder reinvestierte Dollar Wert (Damodaran 2024; Koller et al. 2020). | Theorie |
| Profitabilität: grün | ROC ≥ WACC + 2 %-Punkte | Der Puffer verhindert, dass Messfehler (z. B. beim Beta) die Ampel kippen. Er liegt bewusst unter den 5 %-Punkten, die das Modell in der stabilen Phase als dauerhafte Überrendite zulässt. | Annahme |
| Stabilität: rot | schlechter als BBB | BBB ist die letzte Klasse im *Investment Grade*; alles darunter gilt am Anleihemarkt als spekulativ. | Marktstandard |
| Stabilität: grün | A− oder besser | Abstand von mindestens einer Ratingstufe zur Grenze des Investment Grade. | Annahme |
| Ausschüttung: grün | ≤ 100 % des Free Cashflows über 5 Jahre | Nur was verdient wurde, kann dauerhaft ausgeschüttet werden; der Rest muss aus der Kasse oder mit Schulden bezahlt werden. Fünf Jahre wie bei der Normalisierung, damit einzelne Jahre nicht entscheiden. | Theorie |
| Ausschüttung: rot | > 125 % | Toleranz für vorübergehend höhere Ausschüttungen aus früher angesparter Kasse. | Annahme |
| Branche | ≥ 60 % grün, < 40 % rot | Symmetrisch um die Hälfte: Grün heißt, in der Mehrheit der Kennzahlen besser als das mittlere Unternehmen. Bei fünf Kennzahlen: 3–5 grün, 2 gelb, 0–1 rot. Bei Banken (drei Kennzahlen) gibt es kein Gelb: 2–3 grün, 0–1 rot. | Annahme |
| Gesamturteil | Preis und Qualität getrennt | Ein gutes Unternehmen ist nicht automatisch ein gutes Investment; entscheidend ist, ob der Preis die Qualität bereits enthält. | Prinzip der Bewertung |

Alle Annahmen stehen als Konstanten am Anfang von `domain/scorecard.py`. Eine empirische Kalibrierung (etwa:
welche Grenzen hätten in der Vergangenheit gute von schlechten Investments getrennt?) ist nicht Teil dieser
Arbeit.

### 9.2 Einzelheiten

- **CAGR** $= (\text{Endwert} / \text{Anfangswert})^{1/n} - 1$, nur für positive Werte. $n$ = Anzahl
  Geschäftsjahre, höchstens 5.
- **Kennzahlen je Geschäftsjahr:** nur Geschäftsjahre, die am Stichtag bekannt waren, dazu die letzten vier
  Quartale (TTM). Die Kapitalrendite enthält die kapitalisierte F&E wie in der Bewertung.
- **Kapitalkosten früherer Jahre** (Diagramm Profitabilität): WACC bzw. EK-Kosten der letzten gespeicherten
  Quartalsbewertung bis 75 Tage nach Ende des Geschäftsjahres. Die Quartalsbewertungen werden beim Bewerten
  automatisch nachgerechnet; liegt für frühere Jahre keine vor (Modell bricht ab), gilt der heutige Wert, und
  die Seite weist darauf hin.
- **Branchenkennzahlen:** EBIT-Marge, FCFF in % vom Umsatz, Wachstum, ROC, FK-Quote (niedriger ist besser); bei
  Banken ROE, Ausschüttungsquote, Wachstum.
- **Rating-Schreibweise:** Ältere ICR-Tabellen schreiben z. B. „Aaa/AAA“; gewertet wird der Teil nach dem
  Schrägstrich.
- **Verlustjahre in den Diagrammen:** Ist das Ergebnis vor Steuern eines Geschäftsjahres negativ, wird der FCFF
  mit Steuersatz 0 gerechnet (wie bei den Vorjahren der Normalisierung) und erscheint als negative Säule statt
  als Lücke. Diese Jahre zählen damit auch in der Summe des Kriteriums Ausschüttung mit ihrem negativen Wert
  (vorher als 0). Die Bewertung selbst bricht bei einem Verlust in den letzten vier Quartalen weiterhin ab.
- **Veränderung zum Vorjahr in Grafik 2** (gelb über den Säulen, `year_change` in `domain/explain.py`), für
  Umsatz und Cashflow gleich:

  | Vorjahr → Jahr | Anzeige | Beispiel (FCFF in Mrd. <span>$</span>) |
  |---|---|---|
  | positiv → positiv | Prozent, ab +200 % als „> +200 %“ | 11 → 13: +20 % |
  | negativ → negativ | Prozent auf die Höhe des Verlusts (rote Säule) | −1 → −3: +200 %; −29 → −9: −69 % |
  | positiv → negativ | „ins Minus“ | 13 → −6 |
  | negativ → positiv | „ins Plus“ | −9 → 1 |

  Grund: Bei zwei Verlustjahren ist die Prozentzahl die übliche Rechnung, bezogen auf die Höhe des Verlusts
  (aus 1 Mrd. <span>$</span> Verlust werden 3 Mrd. <span>$</span>, also +200 %); ein Plus heißt hier mehr Verlust, was die rote Säule
  kenntlich macht. Beim Wechsel über die Null gibt es keine anschauliche Prozentzahl, weil sich nicht die
  Größe, sondern die Richtung ändert; deshalb steht dort ein Wort. Die Kappung verhindert, dass ein sehr kleines
  Vorjahr eine riesige Prozentzahl erzeugt (0,5 → 5 wären +900 %); bei einem Vorjahr von genau 0 entfällt die
  Angabe. Negative Säulen (Verlustjahre) sind rot; der Anteil am Umsatz steht im Tooltip. Die TTM-Säule
  überlappt mit dem letzten Geschäftsjahr und bekommt keine Veränderung.
- **Farben in Grafik 3** (`spread_areas` in `views/charts.py`): Renditelinie und Fläche bis zu den
  Kapitalkosten sind grün, wo die Rendite darüber liegt (Wert geschaffen), und rot, wo sie darunter liegt
  (Wert vernichtet). Maßstab ist der WACC bzw. die Eigenkapitalkosten, nicht die Nulllinie: Auch eine positive
  Rendite unter den Kapitalkosten vernichtet Wert. Kreuzen sich die Linien zwischen zwei Jahren, wird der
  Abschnitt am Schnittpunkt geteilt (lineare Verbindung der Jahreswerte). Die Kapitalkosten sind gepunktet.

**Gesamturteil.** Preis (Ampel Bewertung) und Qualität (die übrigen bewerteten Kriterien) werden getrennt
betrachtet. Die Qualität gilt als stark, wenn mindestens die Hälfte grün und keines rot ist.

| Bewertung | Qualität stark | Qualität mit Schwächen |
|---|---|---|
| grün | Attraktiv: gutes Unternehmen zu einem günstigen Preis. | Günstig bewertet – aber das Unternehmen zeigt Schwächen. |
| gelb | Gutes Unternehmen zu einem fairen Preis – ohne Sicherheitsabstand. | Fair bewertet, mit Schwächen – eher abwarten. |
| rot | Ausgezeichnetes Unternehmen – aber zum aktuellen Kurs zu teuer. | Zu teuer und mit Schwächen – kein Kauf. |

### 9.3 Erklärungen im Tooltip

Fährt man über eine Säule oder einen Punkt der Grafiken 2 bis 5, erklärt ein Tooltip die Veränderung zum
Vorjahr (`domain/explain.py`). Die Beiträge ergeben zusammen immer genau die Veränderung.

| Grafik | Stufe 1: welcher Baustein? | Stufe 2: eine Ebene tiefer |
|---|---|---|
| 2 Umsatz | Betrag und Veränderung zum Vorjahr | – |
| 2 FCFF | Beitrag von EBIT, −Steuern, −Investitionen, +Abschreibungen, −Zunahme Working Capital (nach Größe sortiert, Beiträge unter 0,5 Mio. <span>$</span> weggelassen) | EBIT = Umsatz × Marge (Veränderung des Umsatzes, Marge vorher → nachher); Working Capital gebunden oder freigesetzt, mit Vorjahr |
| 2 Jahresüberschuss (Banken) | Beitrag des Umsatzes (ΔUmsatz × alte Nettomarge) und der Nettomarge (Umsatz × ΔMarge) | – |
| 3 Rendite | Abstand zu WACC bzw. Eigenkapitalkosten; Gewinn und Kapital (Jahresbeginn) vorher → nachher, grün, wenn es die Rendite erhöht (mehr Gewinn, weniger Kapital) | Kapitalbaustein mit der größten Veränderung; fiel das Eigenkapital, die Aktienrückkäufe des Vorjahres |
| 4 Kasse und Schulden | Veränderung von Kasse − Schulden = Free Cashflow − Ausschüttung + Übriges | Veränderung von Kasse und Schulden einzeln |
| 5 Ausschüttung | Dividenden + Rückkäufe; gedeckt (Rest) oder Lücke gegenüber dem Cashflow | Lücke: Veränderung von Kasse und Schulden, bezahlt vor allem aus der Kasse oder mit neuen Schulden |

**Jahresübersicht.** Unter jeder der Grafiken 2 bis 5 steht dieselbe Erklärung aufklappbar als ein Satz je
Geschäftsjahr („Warum hat sich … verändert? (erstes–letztes Jahr)“, `cash_story`, `return_story`,
`solidity_story`, `payout_story`): Wert, Veränderung und der wichtigste Baustein mit der Ebene darunter; ein
zweiter Baustein wird genannt, wenn er mindestens 25 % der Veränderung ausmacht („außerdem“ bei gleicher
Richtung, „wirkte dagegen“ bei Gegenrichtung). Veränderungen unter 0,5 Mio. <span>$</span> bzw. 1 Prozentpunkt heißen
„praktisch unverändert“. Die Tooltips bleiben für den schnellen Blick auf ein einzelnes Jahr.

**Beträge** (`amount`, `bar_label`): ab 1 Mrd. <span>$</span> in Mrd. <span>$</span> mit einer Nachkommastelle, darunter in Mio. <span>$</span> ohne
Nachkommastelle; abgeschnitten statt gerundet (1,99 → 1,9; −0,87 → −870 Mio. <span>$</span>), überall mit Einheit (Vorgabe des
Betreuers). Prozentwerte bleiben gerundet. Gerechnet wird mit den ungekürzten Werten; die Summe angezeigter
Bausteine kann deshalb um 0,1 von der angezeigten Veränderung abweichen. Durchgerechnet ist die Grafik 2 in README 3.10, die Grafiken 3 bis 5 stehen unten.

Die TTM-Säule überlappt mit dem letzten Geschäftsjahr und bekommt kein „Warum“. Die Ursachen hinter den
Bausteinen (Produkte, Steuerreformen, Übernahmen) stehen nicht in den Daten.

Beispiel Apple, FY2018 (abgeschnitten): FCFF 38,6 → 90,1 Mrd. <span>$</span> (+51,5 Mrd. <span>$</span>): Working Capital +39,7 Mrd. <span>$</span>
(34,6 Mrd. <span>$</span> freigesetzt, Vorjahr 5,0 Mrd. <span>$</span> gebunden), EBIT +9,5 Mrd. <span>$</span> (Umsatz +16 %, Marge 26,8 → 26,7 %),
Steuern +2,0 Mrd. <span>$</span>, Abschreibungen +746 Mio. <span>$</span>, Investitionen −518 Mio. <span>$</span>.

**Durchgerechnete Beispiele zu den Grafiken 3 bis 5** (Apple, Stichtag 16.10.2024, Beträge in Mrd. <span>$</span>, aus den Rohdaten nachgerechnet; Grafik 2 steht in README 3.10):

**Grafik 3 · Kapitalrendite 2020.** Satz: „2020: 33,4 % (Vorjahr 26,1 %) … – vor allem durch das kleinere Kapital
(−17 %), unter anderem nach Aktienrückkäufen von 66,1 Mrd. <span>$</span>.“ Kapitalrendite = Gewinn (EBIT nach Steuern
inkl. Forschung) ÷ Kapital zu Jahresbeginn: 59,960 ÷ 229,680 = 26,1 % (2019) und 63,447 ÷ 189,877 = 33,4 %
(2020). Der Gewinn stieg um 5,8 %, das Kapital sank um 17,3 %. Verglichen werden die Wirkungen auf die Rendite
als logarithmische Änderungen: Gewinn ln(63,447 ÷ 59,960) = +0,057, Kapital −ln(189,877 ÷ 229,680) = +0,190.
Das Kapital wirkte gut dreimal so stark; „etwa gleich stark“ hieße, dass die kleinere Wirkung mindestens 75 % der
größeren erreicht. Weil das Eigenkapital sank, nennt der Satz die Aktienrückkäufe des Vorjahres (66,116).

**Grafik 4 · Kasse minus Schulden 2019.** Satz: „2019: Kasse − Schulden 97,8 Mrd. <span>$</span> – sank um 24,7 Mrd. <span>$</span>:
Free Cashflow +52,3 Mrd. <span>$</span>, Ausschüttung −80,2 Mrd. <span>$</span>, Übriges +3,1 Mrd. <span>$</span> (Kasse −31,2 Mrd. <span>$</span>, Schulden
−6,4 Mrd. <span>$</span>).“ Kasse und Wertpapiere 237,100 → 205,898, Schulden 114,483 → 108,047; Nettokasse 122,617 →
97,851, also −24,766. Davon Free Cashflow +52,301 und Ausschüttung −80,235; „Übriges“ ist der Rest
(−24,766 − 52,301 + 80,235 = +3,168), also alles, was die Daten nicht weiter aufschlüsseln.

**Grafik 5 · Ausschüttung 2019.** Satz: „2019: 80,2 Mrd. <span>$</span> ausgeschüttet (… Dividenden 14,1 Mrd. <span>$</span>, Rückkäufe
66,1 Mrd. <span>$</span>) – 27,9 Mrd. <span>$</span> mehr als der Free Cashflow, bezahlt vor allem aus der Kasse (−31,2 Mrd. <span>$</span>).“
Ausschüttung = Dividenden 14,119 + Rückkäufe 66,116 = 80,235; Lücke = 80,235 − 52,301 = 27,934. Die Kasse sank
um 31,202, die Schulden ebenfalls (−6,436); weil die Kasse stärker sank, als neue Schulden hinzukamen, lautet der
Satz „aus der Kasse“.

### 9.4 Bewertungsübersicht

Eigene Seite: alle Mitglieder des S&P 500 an einem frei wählbaren Stichtag (`members_at`), bewertet mit
demselben Modell wie der Investment-Check (Beta und FK-Quote automatisch), gespeichert mit
`series = "uebersicht"`. Ein zweiter Aufruf desselben Stichtags rechnet nur Fehlendes; nach einer neuen
Modellversion wird alles neu gerechnet. Einteilung nach der Abweichung $V/P - 1$:

| Gruppe | Abweichung | entspricht der Indikation |
|---|---|---|
| unterbewertet | ≥ +20 % | Kaufen |
| fair bewertet: leicht unterbewertet | 0 bis +20 % | Beobachten/Halten |
| fair bewertet: leicht überbewertet | −20 bis 0 % | Beobachten/Halten |
| überbewertet | < −20 % | Nicht kaufen |
| nicht bewertbar | Abbruch nach Abschnitt 7, mit Grund | – |

Die Seite zeigt bewusst keine Qualitätsampeln und keine Kaufliste: Sie beantwortet nur, wie das Modell den
Kurs am Stichtag einordnet. Ob die Einordnung danach im Kurs sichtbar wird, untersucht Abschnitt 12.

---

## 10 Bewusst anders als Damodaran

Das Modell folgt Damodarans Vorgehen, weicht aber an mehreren Stellen bewusst ab. Die Gründe fallen in drei
Gruppen: **Daten** (die benötigten Angaben liegen nicht vor), **Aufwand** (umsetzbar, aber der Aufwand stand in
keinem Verhältnis zum Nutzen für diese Arbeit) und **WI-Vorgabe** (das WI-Projekt hat es so festgelegt).

| Thema | Damodaran | Dieses Modell | Grund |
|---|---|---|---|
| Rating | tatsächliches Rating der Ratingagenturen, synthetisches nur ohne echtes | immer synthetisch aus der Zinsdeckung | **Daten:** keine Ratings im Datenbestand |
| Beta | Bottom-up: Branchendurchschnitt, um Verschuldung und Kasse bereinigt; bei Mischkonzernen nach Geschäftsbereichen gewichtet | Bottom-up: Median der FMP-Branche bzw. des Sektors, um Verschuldung und seit 2.8.0 auch um die Kasse bereinigt, ein Geschäftsbereich je Unternehmen (seit 2.3.0) | **Daten:** keine Umsätze je Geschäftsbereich. Die Kassenbereinigung ist seit 2.8.0 umgesetzt (Median Wert ÷ Kurs 0,57 → 0,56 allein) |
| Beta-Regression | Renditen mit Dividenden | Kursindex ^GSPC ohne Dividenden, Aktie ebenso | **Daten:** kein Total-Return-Index im Datenbestand |
| Steuersatz | gesetzlicher Satz einschließlich der Steuern der Bundesstaaten (USA, Januar 2026: 25,63 %) | nur Bund: 21 % ab 2018, 35 % davor | **Daten:** eine Zeitreihe der Sätze mit Bundesstaaten liegt nicht vor; die festen Bundessätze sind gesetzlich belegt |
| Nutzungsdauer F&E | je Branche nach R&DConv.xls, im Einzelfall auch je Unternehmen | je Branche nach R&DConv.xls; eine Tabelle für alle Stichtage | **Daten:** Die Tabelle liegt nur als ein Stand ohne Datum vor, nicht als Zeitreihe; die Branchennamen (Value Line) müssen den FMP-Branchen von Hand zugeordnet werden (Abschnitt 13) |
| Dauerwachstum | Standard: gleich dem risikolosen Zins (Excel-Dateien Apple/Microsoft 2024, kein Override) | seit 2.8.0 gleich dem risikolosen Zins, mindestens 0 %; WI-Rechenweg: höchstens der Zins und höchstens das Startwachstum (3.18) | **WI-Vorgabe, seit 2.8.0 geändert** (Schalter). Bis 2.7.1 galt bei Startwachstum ≤ 0 (152 von 470 Unternehmen am 16.10.2024) 0 %. Wirkung allein: Median Wert ÷ Kurs 0,57 → 0,62 ([README 5.6](../README.md#56-vergleich-mit-externen-bewertungen-und-getestete-alternativen)) |
| Weitere Kapitalisierungen | in Einzelfällen auch Marketing (Markenaufbau) oder Schulung | seit 2.8.0 Marketing, wo FMP `sellingAndMarketingExpenses` getrennt und lückenlos positiv ausweist, Nutzungsdauer 3 Jahre; Schulung nicht | **Daten:** FMP weist Marketing nur bei rund einem Drittel der Unternehmen getrennt aus und rechnet Vertriebskosten ein; die 3 Jahre sind eine eigene Annahme. Die Abgrenzung je Unternehmen ist weiter eine Einzelfallentscheidung |
| Leasing | Leasingschulden als Schulden, Zinsanteil zurück ins EBIT; Zinssatz aus den Verträgen | wie Damodaran seit 2.5.5; Zinssatz = Fremdkapitalzins aus dem Rating | **Daten:** Zinssatz der Leasingverträge und Leasingaufwand nicht im Datenbestand. Bis 2.5.4 stand hier „Operating Leases fehlen“ – das traf nicht zu, sie sind in `totalDebt` enthalten (8.4) |
| Normalisierung | Margen über einen ganzen Konjunkturzyklus; bei Rohstoffunternehmen zusätzlich ein normaler Rohstoffpreis | zyklische Unternehmen (Umsatz-Beta) und vorübergehende Verluste: Marge, Rendite und Reinvestitionsquote als Median über 10 Jahre (seit 2.5); sonst Summen über 5 Jahre und Marge des Basisjahres | **Daten:** keine Rohstoffpreise im Datenbestand; die Erkennung über das Umsatz-Beta ist eine eigene Regel |
| Eigenkapital in Schieflage | Eigenkapitalwert ≥ 0, ggf. als Option auf den Unternehmenswert (Black-Scholes) | fairer Wert 0 $ bei Eigenkapitalwert ≤ 0 (seit 2.8.3; bis 2.8.2 Abbruch) | **Daten:** Laufzeit der Schulden fehlt; die Versorger und REITs, die früher die meisten Fälle stellten, laufen seit 2.7.0 über das Dividendenmodell |
| Versorger, REITs (frühere Zeile bis 2.6.x) | oft Dividendenmodell | bis 2.6.x FCFF wie alle anderen; seit 2.7.0 siehe die Zeile „Versorger und REITs“ unten | erledigt in 2.7.0 |
| Unternehmenstypen | eigenes Vorgehen je Lebensphase (z. B. junge Unternehmen über Umsatz und Zielmarge) | Typ wird erkannt; Wachstumsunternehmen (nachhaltig über 20 % Umsatzwachstum) laufen seit 2.7.0 über die Umsatzmethode, alle übrigen Typen mit Standardparametern | **Aufwand** und **WI-Vorgabe** (WI Kap. 4, 9.5); die Schwelle ist eine Entscheidung dieses Projekts |
| Mitarbeiteroptionen | Wert der ausstehenden Optionen vom Eigenkapitalwert abziehen | verwässerte Aktienanzahl | **Daten:** keine Angaben zu Anzahl, Ausübungspreis und Laufzeit der Optionen |
| Sonstige Ansprüche | Pensionslücken, erwartete Kosten aus Klagen und ähnliche Verpflichtungen wie Schulden vom Wert abziehen (Little Book S. 62) | nicht abgezogen; abgezogen werden nur Finanzschulden einschließlich Leasing, Minderheitsanteile und Vorzugsaktien | **Daten:** Pensionslücken und Rückstellungen für Klagen sind in den Bilanzdaten nicht einzeln ausgewiesen, sondern in Sammelposten enthalten (`otherNonCurrentLiabilities`, `otherLiabilities`), die auch Posten ohne Schuldcharakter umfassen |
| Ausfallrisiko | Wert = Fortführungswert × (1 − p) + Notverkaufswert × p; p aus dem Rating (Little Book S. 196–198) | keine Ausfallwahrscheinlichkeit; das Modell unterstellt die Fortführung | **Daten:** Das synthetische Rating liegt vor, die Ausfalltabelle des Buches ließe sich übernehmen (Stand 1971–2007). Der Notverkaufswert steht aber nicht in den Daten und müsste je Unternehmen angenommen werden; fehlt der Zinsaufwand (rund 10 % der Quartale), fällt das Rating zu gut aus. Bei den meisten S&P-500-Unternehmen ist das Rating gut und p klein. Im Ausblick (README 7) |
| Länderrisiko | Länderrisikoprämie nach dem Ort der Geschäftstätigkeit (Umsätze je Land oder Region, Little Book S. 247), nicht nach Sitz oder Berichtswährung | Marktrisikoprämie der USA für alle Unternehmen; risikofreier Zins der USA, weil alle Cashflows in US-Dollar sind (das entspricht Damodaran) | **Daten:** keine Umsätze je Region; das Profil nennt nur den Firmensitz, der bei einigen Mitgliedern außerhalb der USA liegt (z. B. Accenture, Medtronic: Irland; Chubb: Schweiz) |
| Minderheitsanteile, Vorzugsaktien | abziehen, Minderheiten möglichst zum Marktwert | seit 2.5.5 zum Buchwert abgezogen | **Daten:** kein Marktwert der Minderheitsanteile. Bis 2.5.4 nicht abgezogen („meist von geringer Bedeutung“) – das traf nicht zu (8.4) |
| Beteiligungen | gesondert bewerten | zum Buchwert (kurz- und langfristige Wertpapiere) addiert | **Daten:** keine Angaben zu den Beteiligungen |
| Kapitalkosten in der Übergangsphase | gleiten in Jahr 6–10 auf die der stabilen Phase | seit 2.8.0 bis Jahr 5 der heutige WACC, dann in fünf Schritten auf den stabilen (WI-Rechenweg: bis Jahr 10 der heutige) | **WI-Vorgabe, seit 2.8.0 geändert** (Schalter); Wirkung allein: Median 0,57 → 0,56, bei einzelnen Unternehmen bis 30 % |
| Wertpapiere im Kapital | Kapital abzüglich Kasse **und** marktgängiger Wertpapiere (Little Book S. 34) | nur die Kasse wird abgezogen (WI-Projekt); die Wertpapiere stehen zusätzlich in der Brücke zum Eigenkapitalwert | **WI-Vorgabe:** Eine Umstellung wurde getestet (Apple 120 → 180 <span>$</span>) und am 15.12.2026 wieder zurückgenommen, weil die Rendite bei Firmen mit sehr viel Kasse rechnerisch explodiert (Apple 2017: 15.218 %) und der Rückblick keine bessere Vorhersage zeigt |
| Finanzunternehmen | Banken, Versicherer, Investmentbanken, Vermögensverwalter über das Eigenkapital (FCFE); Zahlungsnetzwerke, Börsen, Makler wie normale Unternehmen | seit 2.6.0 feste Liste von Nicht-Banken im FCFF-Pfad; alle übrigen Finanzwerte FCFE | **WI-Vorgabe geändert:** WI Abb. 4.1 unterscheidet nur nach Sektor, dort würden Visa und Mastercard als Banken bewertet. Mit dem Betreuer abzustimmen (offener Punkt, README Abschnitt 6) |
| Versorger und REITs | über die Ausschüttungen (Dividendenmodell) | seit 2.7.0 Eigenkapitalpfad nach der Branche; REITs ohne FFO | **Daten/Modell:** Der Jahresüberschuss der REITs ist durch Abschreibungen gedrückt; FFO wird nicht berechnet |
| Wachstumsunternehmen | Umsatz, Zielmarge der Branche, Reinvestition über Umsatz ÷ Kapital | seit 2.7.0 Umsatzmethode bei nachhaltigem Umsatzwachstum über 20 % (nicht zyklisch) | **Abweichung bei der Schwelle:** Methodenwechsel an der Schwelle erzeugt Sprünge; keine Hysterese |
| Übernahmen | zählen als Reinvestition, über viele Jahre gemittelt | nur CapEx | **Getestet, nicht übernommen:** Mit dem Mittel der Übernahmeausgaben über zehn Jahre ändern sich am 16.10.2024 310 Werte um mehr als 1 %, 127 um mehr als 25 % (Amgen 58 → 149 <span>$</span>, Sba Communications ×25), vier Unternehmen werden nicht mehr bewertbar; die höhere Reinvestition erhöht über Reinvestition × Rendite auch das Wachstum. Das Ergebnis streut zu stark für eine feste Regel |
| Steuerertrag im Basisjahr | bei unplausiblem effektivem Satz den marginalen verwenden | negativer Satz wird auf 0 % begrenzt (WI-Vorgabe) | **Getestet, nicht übernommen:** Mit dem gesetzlichen Satz (21 %) statt 0 % bei Steuerertrag ändern sich am 16.10.2024 43 Werte um mehr als 1 %, 8 um mehr als 10 %; Aptiv (Steuerertrag von 1,86 Mrd. $) sinkt nur von 221 <span>$</span> auf 217 <span>$</span> (Kurs 70 <span>$</span>), Gen Digital wird nicht bewertbar, Wynn springt von −19 % auf +102 % ohne erkennbare Ursache. Kein Nutzen, unerklärter Ausreißer |
| Zykluserkennung | Zyklische Unternehmen über die Branche und den Geschäftsverlauf erkennen | Umsatz-Beta ≥ 2,5 und Korrelation ≥ 0,5 (2.5) | **Daten/Regel:** Die Regel erkennt Airlines, aber nicht Aptiv, PulteGroup, D.R. Horton oder Versicherer. Lockerere Schwellen (1,0 bis 1,5; Korrelation 0,3 bis 0,5) erfassen 117 bis 146 statt 68 Firmen, darunter Google, Abbott, Merck, Johnson & Johnson, Costco und Mastercard, und senken die Zahl der Werte über +100 % nur von 13 auf 11. Nicht geändert; eine bessere Regel wäre eine eigene Entwicklung, keine Damodaran-Vorgabe |

Diese Abweichungen sind keine Fehler, sondern bewusste Vereinfachungen eines automatisierten Modells, das ohne
Eingriffe eines Analysten für jedes S&P-500-Unternehmen und jeden Stichtag rechnen muss. Das Bottom-up-Beta
(seit 2.3.0, um die Kasse bereinigt seit 2.8.0), die branchenabhängige Nutzungsdauer der Forschung (seit 2.1.0), die Normalisierung über den
Zyklus (seit 2.5), Leasing, Minderheitsanteile und Vorzugsaktien (seit 2.5.5) sowie Dauerwachstum gleich dem Zins, gleitende
Kapitalkosten und Marketing (seit 2.8.0) sind inzwischen umgesetzt.

---

## 11 Versionen des Modells

| Version | Änderung |
|---|---|
| 1.0.0 | Umsetzung des WI-Konzepts |
| 1.1.0 | Stichtagsprinzip: keine Information nach dem Stichtag (8.1) |
| 1.2.0 | genauere Aufteilung des Terminal Value |
| 1.3.0 | Untergrenze 0 % für das Dauerwachstum |
| 2.0.0 | normalisiertes Basisjahr, F&E-Kapitalisierung, gesetzlicher Steuersatz, Einreichungsdatum, Rückblick gegen den S&P 500 (8.3, 8.4) |
| 2.1.0 | Nutzungsdauer der F&E je Branche nach Damodaran (R&DConv.xls) statt einheitlich 5 Jahre (4, 13) |
| 2.2.0 | Überrendite der stabilen Phase am WACC der stabilen Phase begrenzt; letzte Verfeinerung aus WI 9.5.6 (8.3) |
| 2.3.0 | Bottom-up-Beta: Median der Vergleichsgruppe statt Beta der einzelnen Aktie (8.4) |
| 2.4.0 | Kapital ≤ 0: Kapitalrendite aus eigener Marge × Umsatz ÷ Kapital der Branche statt Abbruch (8.4) |
| 2.5.0 | zyklische Unternehmen: Marge in 3 Jahren auf den Median über 10 Jahre; Erkennung über das Umsatz-Beta (8.4) |
| 2.5.1 | zyklisch: auch Rendite und Reinvestitionsquote als Median über 10 Jahre (`cycle_base`) |
| 2.5.2 | stabile Rendite mindestens die Kapitalkosten; Abbruch bei Eigenkapitalwert ≤ 0 |
| 2.5.3 | vorübergehender Verlust (Marge ≤ 0, Median > 0) wie zyklisch normalisiert |
| 2.5.4 | vorübergehender Verlust auch bei Ergebnis vor Steuern ≤ 0: Steuersatz 0 im Verlustjahr |
| 2.5.5 | Zinsanteil des Leasings zurück ins EBIT; Minderheitsanteile und Vorzugsaktien vom Eigenkapitalwert abgezogen (8.4) |
| 2.6.0 | Reinvestitionsquote folgt dem 15-%-Wachstumsdeckel (Wachstum ÷ Rendite); Zahlungsnetzwerke, Börsen, Datenanbieter und Versicherungsmakler im FCFF-Pfad (feste Liste V, MA, PYPL, GPN sowie FMP-Branchen „Financial - Data & Stock Exchanges“ und „Insurance - Brokers“) mit eigener Vergleichsgruppe für Beta und Kapitalstruktur |
| 2.7.0 | REITs und regulierte Versorger im Eigenkapitalpfad (Dividendenmodell); Umsatzmethode für nachhaltig wachsende, nicht zyklische Unternehmen (8.4) |
| 2.7.1 | Eigenkapitalpfad: Verlust im Basisjahr wird durch den Durchschnitt der letzten Jahre ersetzt, wenn dieser positiv ist (normalisierter Gewinn nach Damodaran); AIG, Invesco, Truist, Eversource, Ventas am 16.10.2024 bewertbar (470 von 500) |
| 2.8.0 | vier Angleichungen an Damodaran, je mit Schalter: Dauerwachstum = risikoloser Zins; Kapitalkosten gleiten in Jahr 6 bis 10 auf die stabilen (kumulierte Abzinsfaktoren, Terminal Value mit dem Faktor von Jahr 10); Marketing wird wie Forschung kapitalisiert (3 Jahre); Beta der Vergleichsgruppe zusätzlich um die Kasse bereinigt |
| 2.8.1, 2.8.2 | Marketing zählt nur, wenn FMP es über Nutzungsdauer + Normalisierungsjahre (8 Jahre) durchgehend positiv ausweist; negative Werte (General Electric) und Lücken (Sysco) sind Datenfehler, die den Wert verzerren; am 16.10.2024 472 von 500 bewertbar (Hasbro und CarMax neu) |
| 2.8.3 | Eigenkapitalwert ≤ 0: fairer Wert 0 $ statt Abbruch (Damodaran: eine Aktie ist nie weniger als 0 wert); am 16.10.2024 490 von 500 bewertbar, die 18 Unternehmen mit „Schulden übersteigen den Unternehmenswert“ stehen mit −100 %, Median der Abweichung −39,9 % statt −36,8 %; alle übrigen Werte unverändert |

Jede gespeicherte Bewertung enthält die Modellversion, mit der sie gerechnet wurde (`model_version`). Die
Zwischenstände 2.5.0 bis 2.5.3 wurden nur in der Bewertungsübersicht zum 16.10.2024 geprüft; der Rückblick
ist mit 2.8.3 gerechnet (frühere Läufe: 2.3.0 bis 2.8.2); die Gegenproben in Abschnitt 12 (12.1 mit 2.7.1, 12.2 mit 2.7.1 bzw. 2.8.2) wurden nicht neu gerechnet. Version 2.8.3 ändert nur Unternehmen mit Eigenkapitalwert ≤ 0 (18 am 16.10.2024); deren Werte ändern die Vergleichswerte der Gegenproben nicht.

---

## 12 Systematischer Rückblick

Auswertung, keine Änderung am Modell. Umsetzung: `app/pipeline/backtest.py` (Bewertung, Renditen),
`app/domain/evaluation.py` (Statistik). Die Ergebnisse stehen in diesem Abschnitt, nicht in der README.

| Festlegung | Wert | Begründung |
|---|---|---|
| Stichtage | 15.11.2015 bis 15.11.2024, einer je Jahr | Berichte zum dritten Quartal sind eingereicht (SEC-Frist 40 Tage); Zeiträume überlappen sich nicht |
| Unternehmen | alle Mitglieder des S&P 500 am Stichtag (`members_at`) | kein Survivorship-Bias bei der Auswahl |
| Modell | Version 2.8.3 (frühere Läufe mit 2.3.0, 2.4.0, 2.5.4, 2.5.5, 2.6.0, 2.7.0, 2.7.1 und 2.8.2), gespeichert mit `series = "rueckblick"` | dieselbe Bewertung wie im Dashboard |
| Haltedauer | 365 Tage (`HOLDING_DAYS`); mit `--jahre 3` oder `--jahre 5` auch 3 und 5 Jahre (überlappende Zeiträume, nur Stichtage mit Kursdaten bis zum Ende) | WI Tab. 6.3 ist eine Indikation zum Stichtag |
| Rendite | Schlusskurs am oder vor dem Ende ÷ am oder vor dem Stichtag − 1, Kurs höchstens 10 Tage alt | wie der Kurs in der Bewertung; ohne Dividenden, Aktie und Index gleich |
| Mehrrendite | Rendite der Aktie − Rendite des S&P 500 (^GSPC) im selben Zeitraum | in guten Jahren steigt fast jede Aktie |
| Quintile | je Jahr nach Abweichung sortiert, fünf gleich große Gruppen nach Rang; Q1 = höchste Abweichung | Jahre mit unterschiedlichem Marktniveau bleiben vergleichbar |
| Rangkorrelation | Spearman je Jahr (Pearson der Rangplätze, gleiche Werte mit mittlerem Rang), danach Mittelwert über die Jahre | unempfindlich gegen Ausreißer; zeigt, ob das Ergebnis in vielen Jahren gilt |
| Nicht bewertbar | Abbruch nach Abschnitt 7: Unternehmen fehlt in diesem Jahr | WI Kap. 6.2.3 |
| Kein Kurs ein Jahr später | Unternehmen fällt heraus, Anzahl je Jahr wird ausgegeben | Übernahme, Insolvenz, Wechsel des Tickers |

Ergebnis in Kürze (Modell 2.8.3): 5.001 Bewertungsversuche, 4.730 bewertbar (271 Abbrüche, 5,4 %), 44 ohne
Kurs ein Jahr später, 4.686 ausgewertet. Mittlere Rangkorrelation +0,01 (FCFF −0,01, FCFE inkl. REITs und Versorger
+0,09), positiv in 6 von 10 Jahren; Q1 −3,5 %, Q5 −3,2 % Mehrrendite im Mittel. Über drei und fünf Jahre, auch mit
Dividenden, liegt die Rangkorrelation aller Unternehmen zwischen +0,01 und +0,04. Seit 2.8.3 stehen Unternehmen mit
Eigenkapitalwert ≤ 0 mit dem fairen Wert 0 $ im Rückblick; vorher fehlten sie als Abbruch (Abbrüche: 468 → 271).

Frühere Läufe (Datenstand zum jeweiligen Lauf): Mit 2.8.2 waren es 4.533 bewertbar (468 Abbrüche, 9,4 %), 4.492 ausgewertet, Rangkorrelation 0,00 (FCFF −0,03, FCFE +0,09), Q1 −3,2 %, Q5 −2,8 %.
Mit 2.7.1 waren es 4.535 bewertbar (466 Abbrüche), 4.494 ausgewertet, Rangkorrelation −0,01, Q1 −3,1 %, Q5 −2,7 %.
Mit 2.7.0 waren es 4.496 bewertbar (505 Abbrüche), 4.455 ausgewertet, Rangkorrelation −0,01, Q1 −3,1 %, Q5 −2,8 %. Mit 2.6.0 waren es 4.374 bewertbar (627 Abbrüche), 4.333 ausgewertet,
Rangkorrelation −0,01, Q1 −3,3 %, Q5 −2,2 %. Mit 2.5.5 waren es 5.001 Bewertungsversuche, 4.346 bewertbar
(655 Abbrüche, 13,1 %), 38 ohne Kurs ein Jahr später, 4.308 ausgewertet, mittlere Rangkorrelation −0,01 (FCFF −0,01,
FCFE −0,07), positiv in 4 von 10 Jahren; Q1 −2,9 %, Q5 −2,3 %. Mit 2.5.4 waren es 4.321 Fälle, Q1 −3,1 %, Q5 −2,3 %,
Rangkorrelation −0,01. Mit 2.4.0 waren es 4.441 Fälle, Rangkorrelation +0,01, Q1 −3,7 %, Q5 −4,9 % – derselbe Befund.

### 12.1 Sensitivität der Umsatzmethode

Schwelle (20 %), Obergrenze des Startwachstums
(30 %) und Dauer des vollen Wachstums (5 Jahre) sind Entscheidungen dieses Projekts. Um zu zeigen, ob das Ergebnis von
ihnen abhängt, wurde der Rückblick (10 Stichtage, 1 Jahr, Kurs) mit je einem geänderten Wert neu gerechnet. Die
Messung (mit Modell 2.7.1) läuft über die Datendateien ohne Datenbank und weicht daher in der dritten Stelle vom Hauptlauf ab (4.485
statt 4.494 Fälle); mit 2.8.2 nicht wiederholt, weil die Aussage nicht von den Parametern abhing.

| Variante | Firmen-Stichtage mit Umsatzmethode | Q1 (günstigste) | Q5 (teuerste) | Rangkorrelation (Mittel) |
|---|---:|---:|---:|---:|
| **Basis: Schwelle 20 %, Obergrenze 30 %, 5 Jahre volles Wachstum** | 178 | −2,9 % | −2,7 % | −0,004 |
| Schwelle 15 % | 312 | −2,6 % | −2,9 % | −0,005 |
| Schwelle 25 % | 105 | −2,9 % | −2,6 % | −0,005 |
| Obergrenze 20 % | 178 | −3,1 % | −2,6 % | −0,005 |
| Obergrenze 40 % | 178 | −2,9 % | −2,7 % | −0,004 |
| 3 Jahre volles Wachstum | 178 | −2,9 % | −2,8 % | −0,004 |
| 7 Jahre volles Wachstum | 178 | −2,9 % | −2,8 % | −0,004 |

**Befund:** Die Rangkorrelation liegt in allen Varianten bei −0,004 bis −0,005, der Abstand zwischen günstigster und
teuerster Gruppe bleibt innerhalb von etwa 0,5 Prozentpunkten. Das Ergebnis, dass die Abweichung nichts vorhersagt,
hängt also nicht an diesen Parametern. Die Schwelle bestimmt, wie viele Unternehmen die Umsatzmethode bekommen (105 bei
25 %, 178 bei 20 %, 312 bei 15 % von rund 4.500); Obergrenze und Dauer ändern nur die Werte dieser Unternehmen. Die
Wahl der Parameter ist damit eine Frage der Plausibilität (Corona-Erholer und Energiewerte bei 15 % bis 20 %, siehe
[3.8](../README.md#38-verfeinerungen-des-modells)), nicht der Vorhersagegüte.

### 12.2 Gegenproben zum Niveau der Werte

Getestete Alternativen (16.10.2024, 500 Mitglieder; Gegenproben ohne Änderung am Modell, die Rechenskripte gehören nicht zum
Repository). Die Zeilen bis „A + B + Dauerwachstum = Zins“ wurden mit Modell 2.7.1 gerechnet; zwei davon (Dauerwachstum = Zins,
gleitende Kapitalkosten) sind seit 2.8.0 im Modell. Die letzten vier Zeilen messen die Änderungen von 2.8 einzeln auf dem
Stand 2.7.1 und zusammen (Modell 2.8.2); ihr Ausgangswert (469 bewertbar) weicht in einem Unternehmen (BKNG) vom Hauptlauf (470) ab:

| Variante | Beleg bei Damodaran | Median Wert ÷ Kurs | Werte unter 0,2 | Werte über 2 | bewertbar | Rangkorrelation |
|---|---|---:|---:|---:|---:|---:|
| Modell 2.7.1 | – | 0,57 | 49 | 13 | 470 | −0,004 |
| Dauerwachstum = risikoloser Zins | Standard in den Excel-Dateien | 0,62 | 35 | 15 | 471 | −0,006 |
| Zins + gleitende Kapitalkosten (Jahr 6–10) | beides Standard | 0,63 | 36 | 18 | 472 | nicht gerechnet |
| Kapitalrendite stabil = Kapitalkosten | Standard | 0,49 | 53 | 4 | 470 | nicht gerechnet |
| Kapitalrendite stabil: Kapitalkosten + 7 Punkte | Override bei Apple, Microsoft | 0,57 | 48 | 16 | 470 | nicht gerechnet |
| Zins + Gleiten + Kapitalkosten + 7 Punkte | Mischung | 0,65 | 36 | 19 | 472 | −0,002 |
| Umsatzmethode für alle Unternehmen | Annahmen je Unternehmen | 0,70 | 29 | 33 | 479 | nicht gerechnet |
| Normalisierung über 3 statt 5 Jahre | erlaubt: 5 bis 10 Jahre | 0,58 | 44 | 14 | 470 | nicht gerechnet |
| A: Umsatzwachstum, wenn das Fundamentalwachstum ≤ 0 ist | nahe an seiner Umsatzmethode | 0,61 | 39 | 14 | 468 | nicht gerechnet |
| B: gesetzlicher Steuersatz bei Verlust vor Steuern | nicht belegt | 0,57 | 49 | 13 | 475 | nicht gerechnet |
| A + B + Dauerwachstum = Zins | – | 0,66 | 33 | 16 | 474 | nicht gerechnet |
| 2.8: gleitende Kapitalkosten allein | Standard | 0,56 | 48 | 14 | 471 | nicht gerechnet |
| 2.8: Marketing als Investition allein | Little Book / Damodaran | 0,57 | 47 | 14 | 470 | nicht gerechnet |
| 2.8: Beta um die Kasse bereinigt allein | Damodaran | 0,56 | 51 | 13 | 469 | nicht gerechnet |
| **Modell 2.8.2: alle vier Änderungen** | – | **0,63** | **35** | **17** | **472** | **0,00** |

Die Rangkorrelationen stammen aus dem Rückblick über zehn Stichtage (4.485 bis 4.494 Fälle) und unterscheiden sich nicht von null;
Unterschiede von ±0,01 sind Rauschen. Einzelheiten zu den Varianten A und B: Bei A steigen etwa Netflix (0,09 → 0,61), Cencora
(0,13 → 1,15) und Amgen (0,18 → 0,46), andere sinken (EQT 0,91 → 0,26, DuPont 0,40 → 0,19), 104 Werte ändern sich um mehr als 1 %,
Gen Digital und Wynn werden unbewertbar. B macht Bristol-Myers, Caesars, 3M, Newmont und Stanley Black & Decker bewertbar. Der
WI-Abgleich und alle 98 Tests bestanden mit A und B; bei „Dauerwachstum = Zins“ ändert sich der WI-Wert von Apple, deshalb hat diese
Änderung in 2.8.0 einen Schalter (aus im WI-Abgleich, 111 Tests bestehen).

---

## 13 Anhang: Nutzungsdauer der F&E je Branche

Quelle der Jahre: Damodaran, [R&DConv.xls](https://pages.stern.nyu.edu/~adamodar/pc/R&DConv.xls). Zuordnung der
FMP-Branchen: eigene Entscheidung, geprüft am 20.11.2026. *Grobgruppe* = keine passende Einzelbranche, daher
eine von Damodarans sechs Grobgruppen. Im Code: `app/domain/rd_life.py`.

| Sektor (FMP) | Branche (FMP) | Damodaran | Jahre |
|---|---|---|---:|
| Basic Materials | Agricultural Inputs | Chemical (Diversified) | 10 |
| Basic Materials | Aluminum | Aluminum | 5 |
| Basic Materials | Chemicals | Chemical (Basic) | 10 |
| Basic Materials | Chemicals - Specialty | Chemical (Specialty) | 10 |
| Basic Materials | Construction Materials | Cement & Aggregates | 10 |
| Basic Materials | Copper | Copper | 5 |
| Basic Materials | Gold | Gold/Silver Mining | 5 |
| Basic Materials | Industrial Materials | Metals & Mining (Div.) | 5 |
| Basic Materials | Paper, Lumber & Forest Products | Paper & Forest Products | 10 |
| Basic Materials | Silver | Gold/Silver Mining | 5 |
| Basic Materials | Steel | Steel (General) | 5 |
| Communication Services | Advertising Agencies | Advertising | 2 |
| Communication Services | Broadcasting | Entertainment | 3 |
| Communication Services | Entertainment | Entertainment | 3 |
| Communication Services | Internet Content & Information | Internet | 3 |
| Communication Services | Publishing | Publishing | 3 |
| Communication Services | Telecommunications Services | Telecom. Services | 5 |
| Consumer Cyclical | Apparel - Footwear & Accessories | Shoe | 3 |
| Consumer Cyclical | Apparel - Manufacturers | Apparel | 3 |
| Consumer Cyclical | Apparel - Retail | Retail (Special Lines) | 2 |
| Consumer Cyclical | Auto - Dealerships | Retail (Special Lines) | 2 |
| Consumer Cyclical | Auto - Manufacturers | Auto & Truck | 10 |
| Consumer Cyclical | Auto - Parts | Auto Parts (OEM) | 5 |
| Consumer Cyclical | Auto - Recreational Vehicles | Manuf. Housing/Rec Veh | 5 |
| Consumer Cyclical | Department Stores | Retail Store | 2 |
| Consumer Cyclical | Furnishings, Fixtures & Appliances | Furn./Home Furnishings | 3 |
| Consumer Cyclical | Gambling, Resorts & Casinos | Hotel/Gaming | 3 |
| Consumer Cyclical | Home Improvement | Retail Building Supply | 2 |
| Consumer Cyclical | Leisure | Recreation | 5 |
| Consumer Cyclical | Luxury Goods | Apparel | 3 |
| Consumer Cyclical | Packaging & Containers | Packaging & Container | 5 |
| Consumer Cyclical | Personal Products & Services | Non-technological Service *(Grobgruppe)* | 2 |
| Consumer Cyclical | Residential Construction | Homebuilding | 5 |
| Consumer Cyclical | Restaurants | Restaurant | 2 |
| Consumer Cyclical | Specialty Retail | Retail (Special Lines) | 2 |
| Consumer Cyclical | Travel Lodging | Hotel/Gaming | 3 |
| Consumer Cyclical | Travel Services | Internet | 3 |
| Consumer Defensive | Agricultural Farm Products | Food Processing | 3 |
| Consumer Defensive | Beverages - Alcoholic | Beverage (Alcoholic) | 3 |
| Consumer Defensive | Beverages - Non-Alcoholic | Beverage (Soft Drink) | 3 |
| Consumer Defensive | Beverages - Wineries & Distilleries | Beverage (Alcoholic) | 3 |
| Consumer Defensive | Discount Stores | Retail Store | 2 |
| Consumer Defensive | Education & Training Services | Educational Services | 3 |
| Consumer Defensive | Food Confectioners | Food Processing | 3 |
| Consumer Defensive | Food Distribution | Food Wholesalers | 3 |
| Consumer Defensive | Grocery Stores | Grocery | 2 |
| Consumer Defensive | Household & Personal Products | Household Products | 3 |
| Consumer Defensive | Packaged Foods | Food Processing | 3 |
| Consumer Defensive | Tobacco | Tobacco | 5 |
| Energy | Coal | Coal/Alternate Energy | 5 |
| Energy | Oil & Gas Drilling | Oilfield Services/Equip. | 5 |
| Energy | Oil & Gas Equipment & Services | Oilfield Services/Equip. | 5 |
| Energy | Oil & Gas Exploration & Production | Petroleum (Producing) | 5 |
| Energy | Oil & Gas Integrated | Petroleum (Integrated) | 5 |
| Energy | Oil & Gas Midstream | Natural Gas (Diversified) | 10 |
| Energy | Oil & Gas Refining & Marketing | Petroleum (Integrated) | 5 |
| Energy | Solar | Coal/Alternate Energy | 5 |
| Financial Services | Asset Management | Investment Co. (Domestic) | 3 |
| Financial Services | Asset Management - Bonds | Investment Co. (Income) | 3 |
| Financial Services | Asset Management - Global | Investment Co. (Foreign) | 3 |
| Financial Services | Asset Management - Income | Investment Co. (Income) | 3 |
| Financial Services | Asset Management - Leveraged | Investment Co. (Domestic) | 3 |
| Financial Services | Banks | Bank | 2 |
| Financial Services | Banks - Diversified | Bank | 2 |
| Financial Services | Banks - Regional | Bank | 2 |
| Financial Services | Financial - Capital Markets | Securities Brokerage | 2 |
| Financial Services | Financial - Conglomerates | Financial Services | 2 |
| Financial Services | Financial - Credit Services | Financial Services | 2 |
| Financial Services | Financial - Data & Stock Exchanges | Financial Services | 2 |
| Financial Services | Financial - Mortgages | Thrift | 2 |
| Financial Services | Insurance - Brokers | Insurance (Diversified) | 3 |
| Financial Services | Insurance - Diversified | Insurance (Diversified) | 3 |
| Financial Services | Insurance - Life | Insurance (Life) | 3 |
| Financial Services | Insurance - Property & Casualty | Insurance (Prop/Casualty) | 3 |
| Financial Services | Insurance - Reinsurance | Insurance (Prop/Casualty) | 3 |
| Financial Services | Insurance - Specialty | Insurance (Prop/Casualty) | 3 |
| Financial Services | Investment - Banking & Investment Services | Securities Brokerage | 2 |
| Financial Services | Shell Companies | Financial Services | 2 |
| Healthcare | Biotechnology | Drug | 10 |
| Healthcare | Drug Manufacturers - General | Drug | 10 |
| Healthcare | Drug Manufacturers - Specialty & Generic | Drug | 10 |
| Healthcare | Medical - Care Facilities | Medical Services | 3 |
| Healthcare | Medical - Devices | Medical Supplies | 5 |
| Healthcare | Medical - Diagnostics & Research | Precision Instrument | 5 |
| Healthcare | Medical - Distribution | Retail/Tech Service *(Grobgruppe)* | 3 |
| Healthcare | Medical - Equipment & Services | Medical Supplies | 5 |
| Healthcare | Medical - Healthcare Information Services | Healthcare Info Systems | 3 |
| Healthcare | Medical - Healthcare Plans | Medical Services | 3 |
| Healthcare | Medical - Instruments & Supplies | Medical Supplies | 5 |
| Healthcare | Medical - Pharmaceuticals | Drug | 10 |
| Industrials | Aerospace & Defense | Aerospace/Defense | 10 |
| Industrials | Agricultural - Machinery | Machinery | 10 |
| Industrials | Airlines, Airports & Air Services | Air Transport | 10 |
| Industrials | Business Equipment & Supplies | Office Equip & Supplies | 5 |
| Industrials | Conglomerates | Diversified Co. | 5 |
| Industrials | Construction | Building Materials | 5 |
| Industrials | Consulting Services | Industrial Services | 3 |
| Industrials | Electrical Equipment & Parts | Electrical Equipment | 10 |
| Industrials | Engineering & Construction | Industrial Services | 3 |
| Industrials | Industrial - Distribution | Industrial Services | 3 |
| Industrials | Industrial - Machinery | Machinery | 10 |
| Industrials | Industrial - Pollution & Treatment Controls | Environmental | 5 |
| Industrials | Integrated Freight & Logistics | Trucking/Transp. Leasing | 5 |
| Industrials | Manufacturing - Metal Fabrication | Metal Fabricating | 10 |
| Industrials | Manufacturing - Tools & Accessories | Machinery | 10 |
| Industrials | Marine Shipping | Maritime | 10 |
| Industrials | Railroads | Railroad | 5 |
| Industrials | Rental & Leasing Services | Trucking/Transp. Leasing | 5 |
| Industrials | Security & Protection Services | Industrial Services | 3 |
| Industrials | Specialty Business Services | Industrial Services | 3 |
| Industrials | Staffing & Employment Services | Industrial Services | 3 |
| Industrials | Trucking | Trucking/Transp. Leasing | 5 |
| Industrials | Waste Management | Environmental | 5 |
| Real Estate | REIT - Diversified | R.E.I.T. | 3 |
| Real Estate | REIT - Healthcare Facilities | R.E.I.T. | 3 |
| Real Estate | REIT - Hotel & Motel | R.E.I.T. | 3 |
| Real Estate | REIT - Industrial | R.E.I.T. | 3 |
| Real Estate | REIT - Mortgage | R.E.I.T. | 3 |
| Real Estate | REIT - Office | R.E.I.T. | 3 |
| Real Estate | REIT - Residential | R.E.I.T. | 3 |
| Real Estate | REIT - Retail | R.E.I.T. | 3 |
| Real Estate | REIT - Specialty | R.E.I.T. | 3 |
| Real Estate | Real Estate - Services | R.E.I.T. | 3 |
| Technology | Communication Equipment | Telecom. Equipment | 10 |
| Technology | Computer Hardware | Computer & Peripherals | 5 |
| Technology | Consumer Electronics | Electronics | 5 |
| Technology | Electronic Gaming & Multimedia | Computer Software & Svcs | 3 |
| Technology | Hardware, Equipment & Parts | Electronics | 5 |
| Technology | Information Technology Services | Computer Software & Svcs | 3 |
| Technology | Media & Entertainment | Entertainment | 3 |
| Technology | Semiconductors | Semiconductor | 5 |
| Technology | Software - Application | Computer Software & Svcs | 3 |
| Technology | Software - Infrastructure | Computer Software & Svcs | 3 |
| Technology | Software - Services | Computer Software & Svcs | 3 |
| Utilities | Diversified Utilities | Electric Utility (East) | 10 |
| Utilities | General Utilities | Electric Utility (East) | 10 |
| Utilities | Independent Power Producers | Electric Utility (East) | 10 |
| Utilities | Regulated Electric | Electric Utility (East) | 10 |
| Utilities | Regulated Gas | Natural Gas (Distrib.) | 10 |
| Utilities | Regulated Water | Water Utility | 10 |
| Utilities | Renewable Utilities | Electric Utility (East) | 10 |
| – | keine oder unbekannte Branche | Standardwert | 5 |