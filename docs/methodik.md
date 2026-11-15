# Methodik: Annahmen, Stichtagsregeln und Abweichungen vom WI-Konzept

Ergänzung zur [README](../README.md). Die README erklärt *was* das Modell tut und *warum*; dieses Dokument hält
jede einzelne Annahme, jede Regel und jede Abweichung vom WI-Projekt so fest, dass sie im Code wiedergefunden
und nachgeprüft werden kann. Stand: **Modellversion 2.0.0**.

## Inhalt

1. [Überblick](#1-überblick)
2. [Parameter des Modells](#2-parameter-des-modells)
3. [Stichtagsregeln](#3-stichtagsregeln)
4. [Datenaufbereitung](#4-datenaufbereitung)
5. [Rechenweg FCFF](#5-rechenweg-fcff)
6. [Rechenweg FCFE](#6-rechenweg-fcfe)
7. [Ersatzregeln und Abbruch](#7-ersatzregeln-und-abbruch)
8. [Abweichungen vom WI-Konzept](#8-abweichungen-vom-wi-konzept)
9. [Investment-Check](#9-investment-check)
10. [Versionen des Modells](#10-versionen-des-modells)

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
| `EXCESS_RETURN_CAP` | 0,05 | stabile Kapital- bzw. Eigenkapitalrendite höchstens Kapitalkosten + 5 %-Punkte | WI (3.17), (3.22); Damodaran: dauerhafte Überrendite höchstens 4–5 %-Punkte |
| `BETA_STABLE` | 1,0 | Beta in der stabilen Phase | WI Kap. 3.4: reife Unternehmen nähern sich dem Marktrisiko |
| `SIGNAL_THRESHOLD` | 0,20 | Grenze der Indikation „Kaufen“ / „Nicht kaufen“ | WI Tab. 6.3 |
| `MAX_START_GROWTH` | 0,15 | Obergrenze des Startwachstums | Annahme dieser Arbeit; seit 2.0.0 nur noch Sicherheitsnetz |
| `MIN_STABLE_GROWTH` | 0,0 | Untergrenze des Dauerwachstums | Annahme dieser Arbeit: kein ewiges Schrumpfen eines S&P-500-Unternehmens |
| `NORMALIZATION_YEARS` | 5 | Jahre für das normalisierte Basisjahr | Damodaran: fünf bis zehn Jahre; WI 9.5.6 |
| `MIN_NORMALIZATION_YEARS` | 3 | Mindestzahl Jahre, sonst einzelnes Basisjahr | Annahme: Mittelwert aus zwei Jahren wäre kaum stabiler |
| `RD_LIFE_YEARS` | 5 | Nutzungsdauer kapitalisierter Forschung und Entwicklung | Annahme für alle Branchen; Damodaran nennt je Branche zwei bis zehn Jahre |
| `US_TAX_RATES` | 21 % ab 2018, 35 % davor | gesetzlicher Körperschaftsteuersatz des Bundes | Tax Cuts and Jobs Act 2017; Steuern der Bundesstaaten nicht enthalten |
| `REPORT_DELAY_DAYS` | 45 | Ersatzregel für die Veröffentlichung eines Quartals | SEC-Frist 10-Q: 40 Tage |

### Daten zum Stichtag (`app/pipeline/inputs.py`)

| Konstante | Wert | Bedeutung |
|---|---|---|
| `MIN_FILING_LAG_DAYS` | 10 | Einreichungsdatum früher als 10 Tage nach Quartalsende gilt als unplausibel → Ersatzregel |
| `SPARE_QUARTERS` | 3 | so viele zusätzliche Quartale werden geladen, weil die neuesten am Stichtag noch nicht eingereicht sein können |
| `INCOME_QUARTERS` | 40 | GuV-Quartale je Bewertung: 5 Jahre Normalisierung + 5 Jahre F&E-Historie davor |
| `MAX_PRICE_AGE_DAYS` | 10 | ältester zulässiger Kurs vor dem Stichtag |
| `MIN_PEERS` | 5 | Mindestzahl Vergleichsunternehmen für den Branchenmedian der FK-Quote |
| `MARKET_INDEX` | `^GSPC` | Marktportfolio für Beta und Rückblick |

### Beta (`app/domain/beta.py`)

| Konstante | Wert | Bedeutung |
|---|---|---|
| `BETA_MONTHS` | 60 | Monatsrenditen in der Regression (Damodaran: zwei bis fünf Jahre) |
| `BETA_MIN_MONTHS` | 36 | weniger Monate → keine Regression, Beta aus dem FMP-Profil |

### Investment-Check (`app/domain/scorecard.py`, `app/pipeline/check.py`)

| Konstante | Wert | Bedeutung |
|---|---|---|
| `SIGNAL_LIMIT` | 0,20 | Ampel Bewertung (gleiche Grenze wie die Indikation) |
| `GROWTH_MARGIN` | 0,02 | Umsatzwachstum muss das Dauerwachstum um 2 %-Punkte übertreffen |
| `RETURN_MARGIN` | 0,02 | Kapitalrendite muss die Kapitalkosten um 2 %-Punkte übertreffen |
| `PAYOUT_TOLERANCE` | 1,25 | Ausschüttung bis 125 % des Free Cashflows noch gelb |
| `YEARS` | 10 | Geschäftsjahre in den Diagrammen |
| `FILING_WINDOW` | 75 Tage | Kapitalkosten eines Geschäftsjahres: letzte gespeicherte Bewertung bis 75 Tage nach Jahresende |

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
| Beta | Regression über die 60 vollständigen Monate vor dem Monat des Stichtags | `estimate_beta` |
| Vergleichsunternehmen | Mitglieder des S&P 500 am Stichtag (Aufnahmen und Entfernungen) | `members_at`, `sector_median_debt_ratio` |
| Verlauf | ein Stichtag je Quartal: der Tag, an dem der Bericht eingereicht wurde | `history_dates` |

**Bewusste Ausnahme:** Der Rückblick (Seite Herleitung, Abschnitt 5) verwendet Kurse **nach** den Stichtagen,
denn er prüft gerade, wie sich die Aktie danach entwickelt hat. Er beeinflusst keine Bewertung.

**Nicht stichtagsgenau** (Grenzen, siehe README Kap. 6): Sektor aus dem heutigen Profil; FMP liefert jeweils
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

**F&E-Historie.** Für jeden Block der F&E-Aufwand (`researchAndDevelopmentExpenses`), bis zu zehn Jahre zurück.
Fehlende ältere Jahre zählen als 0; das unterschätzt das Forschungsvermögen bei kurzer Historie, die Anwendung
gibt dann einen Hinweis aus.

**Ausschüttung.** Dividenden + Netto-Aktienrückkäufe; Rückkäufe zählen nur, soweit sie die Ausgabe neuer Aktien
übersteigen (`shareholder_payout`, `net_share_repurchases`).

---

## 5 Rechenweg FCFF

Umsetzung: `value_fcff` in `domain/valuation.py`. Jeder Schritt erscheint mit Zahlen auf der Seite Rechenweg.

| Schritt | Formel | WI |
|---|---|---|
| Steuersatz $t$ | Steueraufwand ÷ Ergebnis vor Steuern, begrenzt auf 0–99 % | (3.3) |
| EBIT nach Steuern | EBIT × (1 − $t$) | (3.3) |
| Netto-Reinvestition | CapEx − Abschreibungen + ΔWorking Capital | Tab. 5.2 |
| FCFF | EBIT nach Steuern − Netto-Reinvestition | (3.6) |
| Netto-Investition Forschung | F&E-Aufwand − Abschreibung der kapitalisierten F&E | – (2.0.0) |
| Forschungsvermögen | $\sum_{k=0}^{n-1} R_{-k}\,(n-k)/n$ mit $R_{-k}$ = F&E-Aufwand vor $k$ Jahren | – (2.0.0) |
| Investiertes Kapital | Eigenkapital + Schulden − Kasse (Vorjahr) + Forschungsvermögen (Vorjahr) | (3.5) |
| Kapitalrendite (ROC) | (EBIT nach Steuern + Netto-Investition Forschung) ÷ investiertes Kapital | (3.1) |
| Reinvestitionsquote | (Netto-Reinvestition + Netto-Investition Forschung) ÷ Gewinn wie in der Zeile darüber | (3.4) |
| Normalisierung | ROC = Σ Gewinn ÷ Σ Kapital, Reinvestitionsquote = Σ Reinvestition ÷ Σ Gewinn über bis zu 5 Jahre | – (2.0.0) |
| Startwachstum | Reinvestitionsquote × ROC, höchstens 15 % | (3.2) |
| Eigenkapitalkosten | $r_f + \beta \cdot \text{ERP}$ | (3.12) |
| Rating, Aufschlag | Zinsdeckung EBIT ÷ Zinsaufwand → Klasse der ICR-Tabelle | (3.14) |
| Fremdkapitalkosten | $(r_f + \text{Aufschlag}) \cdot (1 - t_{\text{gesetzlich}})$ | (3.13) |
| WACC | Gewichte aus Börsenwert und Schulden | (2.4), (3.15), (3.16) |
| Dauerwachstum | $\max(0,\ \min(r_f,\ g_{\text{start}}))$ | (3.18) |
| ROC stabil | $\min(\text{ROC},\ \text{WACC} + 5\,\%)$ | (3.17) |
| Reinvestitionsquote stabil | Dauerwachstum ÷ ROC stabil | (3.19) |
| WACC stabil | $\beta = 1$, FK-Quote = Branchenmedian | (3.20) |
| Projektion je Jahr | Umsatz wächst mit dem Wachstum des Jahres; FCFF = Umsatz × (EBIT-Marge × (1 − Steuersatz des Jahres) + F&E-Marge) × (1 − Reinvestitionsquote des Jahres) | Tab. 5.3 |
| Konvergenz | Wachstum, Reinvestitionsquote und Steuersatz laufen linear in zehn Schritten vom Start- zum Zielwert | (5.1) |
| Terminal Value | FCFF$_{11}$ ÷ (WACC stabil − Dauerwachstum), abgezinst mit dem WACC über 10 Jahre | (3.24) |
| Unternehmenswert | Barwerte Jahre 1–10 + Barwert Terminal Value | (3.25) |
| Eigenkapitalwert | Unternehmenswert + Kasse + kurz- und langfristige Wertpapiere − Schulden | (3.26) |
| Wert je Aktie | Eigenkapitalwert ÷ verwässerte Aktienanzahl | – |

**Einheitliche Marge.** Die EBIT-Marge und die F&E-Marge des Basisjahres gelten unverändert für alle zehn Jahre
(WI Kap. 5.1.3). Die F&E-Kapitalisierung ändert den FCFF nicht, nur Kapitalrendite, Reinvestitionsquote und
damit das Wachstum.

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
| Eigenkapitalkosten | $r_f + \beta \cdot \text{ERP}$, stabile Phase mit $\beta = 1$ | (3.12) |
| ROE stabil | $\min(\text{ROE},\ \text{EK-Kosten stabil} + 5\,\%)$ | (3.22) |
| Reinvestitionsquote stabil | Dauerwachstum ÷ ROE stabil | (3.23) |
| Terminal Value, Wert je Aktie | FCFE$_{11}$ ÷ (EK-Kosten stabil − Dauerwachstum); Summe der Barwerte = Eigenkapitalwert | Tab. 5.9 |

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
| Weniger als 3 Jahre für die Normalisierung | einzelnes Basisjahr wie im WI-Projekt; ist dessen Wachstum nicht positiv, historisches Umsatz- bzw. Gewinnwachstum | WI Kap. 3.2 |
| Startwachstum über 15 % | auf 15 % begrenzt | diese Arbeit (1.x) |
| Dauerwachstum unter 0 % | auf 0 % angehoben | diese Arbeit (1.3.0) |
| Weniger als 36 Monatsrenditen | Beta aus dem FMP-Profil (heutiger Wert, gekennzeichnet) | diese Arbeit |
| Weniger als 5 Vergleichsunternehmen | eigene FK-Quote statt Branchenmedian | diese Arbeit |
| F&E-Historie kürzer als die Nutzungsdauer | fehlende Jahre zählen als 0, Hinweis | diese Arbeit (2.0.0) |
| Typ nicht „Mature“ oder „Financial“ | Standardparameter, Hinweis | WI Kap. 4 |

**Abbruch** (`ValuationError`, WI Kap. 6.2.3: Berechnung aussetzen statt eine sinnlose Zahl ausgeben):

- weniger als 8 GuV- oder 5 Bilanzquartale bekannt; GuV und Cashflow enden nicht im selben Quartal
- kein Kurs innerhalb von 10 Tagen vor dem Stichtag; Zins, ERP oder ICR-Tabelle fehlen
- kein Beta (weder Regression noch Profil)
- Ergebnis vor Steuern ≤ 0 im Basisjahr (Steuersatz nicht bestimmbar)
- investiertes Kapital oder EBIT nach Steuern ≤ 0 (FCFF-Pfad nicht anwendbar)
- weder fundamentales noch historisches Wachstum bestimmbar
- WACC bzw. Eigenkapitalkosten der stabilen Phase ≤ Dauerwachstum (Terminal Value nicht definiert)

---

## 8 Abweichungen vom WI-Konzept

Der Abgleich mit den Rechenbeispielen des WI-Projekts (`python -m app.domain.check_valuation`, README 5.1)
rechnet mit den WI-Eingaben und **ohne** die Eingaben der Version 2.0.0. Er belegt, dass die Grundformeln dem
WI-Konzept entsprechen. Alle folgenden Abweichungen betreffen die Daten und die Verfeinerungen.

### 8.1 Stichtagsprinzip (Versionen 1.0.0 bis 1.1.0)

| Größe | WI-Projekt | Umsetzung | Grund |
|---|---|---|---|
| Basisjahr | letzte vier Quartale zum Zeitpunkt der Bearbeitung | letzte vier am Stichtag bekannte Quartale | kein Look-ahead |
| Marktrisikoprämie | Wert des Stichtagsjahres | Wert des Vorjahres | Wert des Stichtagsjahres erscheint erst im Folgejahr |
| Beta | FMP-Profil | eigene Regression, 60 Monate vor dem Stichtag | Profilwert ist ein heutiger Wert |
| FK-Quote stabile Phase | Branchenmedian | Median nur über die S&P-500-Mitglieder am Stichtag | Survivorship-Bias vermeiden |

Wirkung bei Apple zum 16.10.2024: 92,71 \$ (WI-Projekt) → 117,31 \$ (WI-Rechenweg mit Stichtagsdaten).

### 8.2 Ergänzungen dieser Arbeit (Versionen 1.x)

| Ergänzung | Version | Grund |
|---|---|---|
| Obergrenze Startwachstum 15 % | 1.x | Ausreißerjahre (Apple 2021: 26,8 % Startwachstum) |
| Genauere Aufteilung des Terminal Value | 1.2.0 | Darstellung im Dashboard |
| Untergrenze Dauerwachstum 0 % | 1.3.0 | Krisenjahre (JPMorgan 2020: −26,6 % Startwachstum) |

### 8.3 Verfeinerungen nach WI 9.5.6 (Version 2.0.0)

Das WI-Projekt nennt in Kap. 9.5.6 sechs Verfeinerungen, die für das Praxisprojekt vorgesehen sind:

| Geplante Verfeinerung | Stand | Umsetzung |
|---|---|---|
| Konvergenz von effektivem und marginalem Steuersatz | umgesetzt | Steuersatz läuft in zehn Schritten auf 21 % (vor 2018 35 %); Fremdkapitalkosten mit dem gesetzlichen Satz |
| Glättung von ROC, Reinvestitionsrate und Wachstum über mehrere Jahre | umgesetzt | Summen über fünf Jahre |
| Normalisierung der Aktienrückkäufe im FCFE-Pfad | umgesetzt | über die Normalisierung der Reinvestitionsquote |
| ROC-Deckelung auf Basis des WACC der stabilen Phase | offen | heute: operativer WACC + 5 %-Punkte |
| Länderspezifische Marktrisikoprämie und risikofreier Zins | nicht nötig | nur US-Unternehmen des S&P 500 |
| Größenabhängige ICR-Tabelle | nicht nötig | nur Large Caps (so auch WI 9.5.4) |

### 8.4 Über das WI-Konzept hinaus (Version 2.0.0)

| Änderung | WI-Projekt | Umsetzung | Grund |
|---|---|---|---|
| Kapitalisierung von Forschung und Entwicklung | als Grenze genannt, bewusst nicht umgesetzt (WI 9.4) | einheitlich 5 Jahre Nutzungsdauer | Ohne sie ergäbe die Normalisierung bei Apple ein Wachstum von −0,25 % und einen fairen Wert von 76,40 \$ |
| Stichtagsregel | – | Einreichungsdatum statt 45 Tage | Jahresberichte in 70,6 % der Fälle später als 45 Tage eingereicht |
| Rückblick | – | Kursänderung minus Änderung des S&P 500 | In guten Börsenjahren steigt fast jede Aktie |

### 8.5 Wirkung (Apple zum 16.10.2024)

| Rechenweg | Startwachstum | Fairer Wert |
|---|---|---|
| WI-Rechenweg mit Stichtagsdaten | 4,63 % | 117,31 \$ |
| nur gesetzlicher Steuersatz | 4,63 % | 111,78 \$ |
| nur Normalisierung | −0,25 % | 76,40 \$ |
| nur F&E | 7,27 % | 138,21 \$ |
| Normalisierung + F&E | 3,98 % | 123,25 \$ |
| **Modell 2.0.0** | **3,98 %** | **117,93 \$** |

Im Verlauf 2016–2024 (36 Stichtage) sinkt die Zahl der Änderungen des fairen Werts um mehr als 25 % von einem
Quartal zum nächsten bei Apple von 11 auf 1, bei JPMorgan von 11 auf 4. Ob das Modell dadurch treffsicherer
ist, ist nicht untersucht.

---

## 9 Investment-Check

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

**Einzelheiten.**

- **CAGR** $= (\text{Endwert} / \text{Anfangswert})^{1/n} - 1$, nur für positive Werte. $n$ = Anzahl
  Geschäftsjahre, höchstens 5.
- **Kennzahlen je Geschäftsjahr:** nur Geschäftsjahre, die am Stichtag bekannt waren, dazu die letzten vier
  Quartale (TTM). Die Kapitalrendite enthält die kapitalisierte F&E wie in der Bewertung.
- **Kapitalkosten früherer Jahre** (Diagramm Profitabilität): WACC bzw. EK-Kosten der letzten gespeicherten
  Quartalsbewertung bis 75 Tage nach Ende des Geschäftsjahres. Ohne gespeicherten Verlauf gilt für alle Jahre der
  heutige Wert; die Seite weist darauf hin.
- **Branchenkennzahlen:** EBIT-Marge, FCFF in % vom Umsatz, Wachstum, ROC, FK-Quote (niedriger ist besser); bei
  Banken ROE, Ausschüttungsquote, Wachstum.
- **Rating-Schreibweise:** Ältere ICR-Tabellen schreiben z. B. „Aaa/AAA“; gewertet wird der Teil nach dem
  Schrägstrich.

**Gesamturteil.** Preis (Ampel Bewertung) und Qualität (die übrigen bewerteten Kriterien) werden getrennt
betrachtet. Die Qualität gilt als stark, wenn mindestens die Hälfte grün und keines rot ist.

| Bewertung | Qualität stark | Qualität mit Schwächen |
|---|---|---|
| grün | Attraktiv: gutes Unternehmen zu einem günstigen Preis. | Günstig bewertet – aber das Unternehmen zeigt Schwächen. |
| gelb | Gutes Unternehmen zu einem fairen Preis – ohne Sicherheitsabstand. | Fair bewertet, mit Schwächen – eher abwarten. |
| rot | Ausgezeichnetes Unternehmen – aber zum aktuellen Kurs zu teuer. | Zu teuer und mit Schwächen – kein Kauf. |

---

## 10 Versionen des Modells

| Version | Änderung |
|---|---|
| 1.0.0 | Umsetzung des WI-Konzepts |
| 1.1.0 | Stichtagsprinzip: keine Information nach dem Stichtag (8.1) |
| 1.2.0 | genauere Aufteilung des Terminal Value |
| 1.3.0 | Untergrenze 0 % für das Dauerwachstum |
| 2.0.0 | normalisiertes Basisjahr, F&E-Kapitalisierung, gesetzlicher Steuersatz, Einreichungsdatum, Rückblick gegen den S&P 500 (8.3, 8.4) |

Jede gespeicherte Bewertung enthält die Modellversion, mit der sie gerechnet wurde (`model_version`).