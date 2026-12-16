# DCF-Bewertung nach Damodaran für Unternehmen des S&P 500

Praxisprojekt · Technische Hochschule Köln · Philipp Eichner · Betreuung: Prof. Johann Schaible · 7. Semester

Eine Webanwendung, die Unternehmen des S&P 500 zu einem frei wählbaren historischen Stichtag mit einem
Discounted-Cashflow-Modell nach Aswath Damodaran bewertet und daraus die Frage beantwortet: **Lohnt es sich,
in dieses Unternehmen zu investieren?** Dazu stellt sie dem fairen Wert fünf Qualitätskriterien (Wachstum,
Profitabilität, finanzielle Stabilität, Ausschüttung, Branche) gegenüber, zeigt den Rechenweg vollständig,
rechnet dieselbe Bewertung für jedes Quartal der letzten zehn Jahre nach und vergleicht das Unternehmen mit
seiner Branche. Eine Bewertungsübersicht zeigt, wie das Modell alle Unternehmen des S&P 500 an einem Stichtag
einordnet (unterbewertet, fair bewertet, überbewertet). Das Bewertungsmodell selbst wurde im vorangegangenen WI-Projekt konzipiert. Diese Arbeit setzt es
um, legt dabei besonderes Gewicht auf **stichtagsgenaue Daten** (eine Bewertung zum 16.10.2024 verwendet nur
Informationen, die an diesem Tag öffentlich bekannt waren) und ergänzt die im WI-Projekt für das Praxisprojekt
**geplanten Verfeinerungen** nach Damodaran: normalisiertes Basisjahr, gesetzlicher Steuersatz und eine am
WACC der stabilen Phase gemessene Überrendite, ergänzt um die Kapitalisierung von Forschung und Entwicklung,
ein Bottom-up-Beta und die Normalisierung zyklischer Unternehmen über einen ganzen Zyklus
([3.8](#38-verfeinerungen-des-modells)).

---

## Kurzfassung

**Aufgabe.** Eine Webanwendung bewertet Unternehmen des S&P 500 zu einem frei wählbaren historischen Stichtag mit
einem Discounted-Cashflow-Modell nach Damodaran und beantwortet, ob eine Investition lohnt. Es verwendet nur
Informationen, die am Stichtag öffentlich bekannt waren.

**Umsetzung.** Das Modell des WI-Projekts ist vollständig umgesetzt und mit dessen Rechenweg abgeglichen (Apple
92,71 $, JPMorgan 323,08 $; der Abgleich besteht in jeder Modellversion). Darüber hinaus folgt es Damodaran in elf
Punkten: normalisiertes Basisjahr, kapitalisierte Forschung, gesetzlicher Steuersatz, Bottom-up-Beta, Zyklusnormalisierung,
Leasing, Minderheitsanteile, Wachstumsdeckel mit Reinvestition, Nicht-Banken, Dividendenmodell für Versorger und REITs
sowie Umsatzmethode für nachhaltig wachsende Unternehmen ([3.8](#38-verfeinerungen-des-modells)). Jede Änderung ist
versioniert (aktuell 2.7.1), begründet und mit Vorher-nachher-Zahlen belegt; 98 automatische Tests.

**Ergebnis.** Am 16.10.2024 sind 470 von 500 Unternehmen bewertbar; für die 30 übrigen nennt die README jeweils den Grund
([3.9](#39-nicht-bewertbare-unternehmen)). Ein systematischer Rückblick über 4.494
Bewertungen (2015 bis 2024) zeigt **keine Vorhersagekraft**: Die laut Modell günstigsten 20 % liefen im Mittel nicht
besser als die teuersten (−3,1 % gegenüber −2,7 % Mehrrendite), die Rangkorrelation liegt bei −0,01, auch über drei
und fünf Jahre und mit Dividenden. Das ist kein Rechenfehler, sondern entspricht dem Wesen der Methode: Ein DCF-Modell
schätzt, was ein Unternehmen wert ist, nicht wann der Kurs diesen Wert erreicht ([5.5](#55-systematischer-rückblick)).

**Grenzen.** REITs liegen weit unter dem Kurs (der Jahresüberschuss ist durch Abschreibungen gedrückt; FFO wird nicht
verwendet, weil sich dessen Einsatz durch Damodaran nicht belegen ließ). Netflix und Palantir erreichen die Schwelle der
Umsatzmethode nicht und bleiben um etwa −90 % unterbewertet, SBA Communications ist wegen negativen Eigenkapitals nicht
bewertbar. An der Wachstumsschwelle wechselt die Methode, bei Grenzfällen entstehen Sprünge. Schwellen und Obergrenzen
der Umsatzmethode sind Entscheidungen dieses Projekts, keine Vorgaben von Damodaran ([6](#6-grenzen-des-modells)).

**Das Dashboard** zeigt den Rechenweg Schritt für Schritt, einen Investment-Check mit fünf Kriterien, den Verlauf über
zehn Jahre, den Branchenvergleich und eine Bewertungsübersicht aller Mitglieder. Die Erklärungstexte unter den Grafiken
erzeugt keine KI: Sie entstehen nach festen Regeln aus den Geschäftsjahreszahlen ([3.10](#310-herkunft-der-erklärungen)).

---

## Inhaltsverzeichnis

1. [Einleitung](#1-einleitung)
   1. [Problemstellung](#11-problemstellung)
   2. [Zielsetzung und Abgrenzung](#12-zielsetzung-und-abgrenzung)
2. [Grundlagen](#2-grundlagen)
   1. [Finanzwirtschaftliche Grundlagen](#21-finanzwirtschaftliche-grundlagen)
   2. [Statistische Grundlagen](#22-statistische-grundlagen)
   3. [Technologische Grundlagen](#23-technologische-grundlagen)
   4. [Datengrundlage](#24-datengrundlage)
3. [Konzeption](#3-konzeption)
   1. [Vorgehen](#31-vorgehen)
   2. [Stichtagsprinzip](#32-stichtagsprinzip)
   3. [Bewertungsablauf](#33-bewertungsablauf)
   4. [Kapitalkosten und Beta](#34-kapitalkosten-und-beta)
   5. [Wachstum, Konvergenz und Terminal Value](#35-wachstum-konvergenz-und-terminal-value)
   6. [Modellindikation](#36-modellindikation)
   7. [Investment-Check](#37-investment-check)
   8. [Verfeinerungen des Modells](#38-verfeinerungen-des-modells)
   9. [Nicht bewertbare Unternehmen](#39-nicht-bewertbare-unternehmen)
   10. [Herkunft der Erklärungen](#310-herkunft-der-erklärungen)
4. [Entwurf und Implementierung](#4-entwurf-und-implementierung)
   1. [Architektur](#41-architektur)
   2. [Verzeichnisstruktur](#42-verzeichnisstruktur)
   3. [Datenfluss](#43-datenfluss)
   4. [Datenmodell](#44-datenmodell)
   5. [Module im Einzelnen](#45-module-im-einzelnen)
   6. [Containerisierung und Sicherheit](#46-containerisierung-und-sicherheit)
   7. [Tests](#47-tests)
5. [Resultate](#5-resultate)
   1. [Validierung gegen das WI-Projekt](#51-validierung-gegen-das-wi-projekt)
   2. [Fallbeispiel Apple zum 16.10.2024](#52-fallbeispiel-apple-zum-16102024)
   3. [Dashboard](#53-dashboard)
   4. [Performance](#54-performance)
   5. [Systematischer Rückblick](#55-systematischer-rückblick)
   6. [Vergleich mit externen Bewertungen und getestete Alternativen](#56-vergleich-mit-externen-bewertungen-und-getestete-alternativen)
6. [Grenzen des Modells](#6-grenzen-des-modells)
7. [Fazit und Ausblick](#7-fazit-und-ausblick)
8. [Installation und Bedienung](#8-installation-und-bedienung)
9. [Hinweis zur Nutzung von KI](#9-hinweis-zur-nutzung-von-ki)
10. [Literaturverzeichnis](#10-literaturverzeichnis)

Ergänzend beschreibt [docs/methodik.md](docs/methodik.md) jede Annahme, jeden Parameter und jede Abweichung vom
WI-Konzept im Detail, jeweils mit der Stelle im Code.

---

## 1 Einleitung

### 1.1 Problemstellung

Der faire Wert einer Aktie lässt sich nach dem Discounted-Cashflow-Verfahren als Barwert der künftigen freien
Zahlungsüberschüsse bestimmen. Das Verfahren ist in der Theorie gut beschrieben, in der Praxis aber aufwendig:
Für eine einzige Bewertung werden Gewinn- und Verlustrechnung, Kapitalflussrechnung und Bilanz der letzten
Quartale, ein Aktienkurs, ein risikoloser Zins, eine Marktrisikoprämie, ein Beta, eine Bonitätstabelle und
Vergleichswerte der Branche benötigt. Jede dieser Größen hat ein eigenes Veröffentlichungsdatum.

Daraus ergeben sich vier Probleme:

- **Aufwand und Nachvollziehbarkeit.** Tabellenkalkulationen werden schnell unübersichtlich; welche Zahl aus
  welcher Quelle stammt, ist im Nachhinein oft nicht mehr erkennbar.
- **Zukunftswissen in historischen Bewertungen (Look-ahead-Bias).** Wer heute eine Bewertung „zum 16.10.2024“
  rechnet, greift leicht auf Zahlen zurück, die damals noch nicht veröffentlicht waren: das nächste
  Quartal, die Marktrisikoprämie des laufenden Jahres oder das heutige Beta. Die Bewertung wirkt dann
  treffsicherer, als sie es zum Stichtag hätte sein können.
- **Einzelwerte statt Entwicklung.** Ein einzelner fairer Wert sagt wenig. Aussagekräftig wird er erst im
  zeitlichen Verlauf und im Vergleich mit der Branche.
- **Preis ist nicht gleich Qualität.** Ob sich eine Investition lohnt, hängt nicht nur davon ab, ob eine
  Aktie günstig ist, sondern auch davon, ob das Unternehmen wächst, mehr als seine Kapitalkosten verdient und
  solide finanziert ist. Ein günstiger Kurs kann ebenso ein Warnsignal sein wie ein hoher Kurs ein Zeichen
  von Qualität.

### 1.2 Zielsetzung und Abgrenzung

Ziel ist eine Anwendung, die

1. das im WI-Projekt entworfene Bewertungsmodell (FCFF-Pfad für Industrieunternehmen, FCFE-Pfad für
   Finanzunternehmen) **exakt** umsetzt und gegen die Rechenbeispiele des WI-Projekts prüfbar ist; darauf
   aufbauend werden die im WI-Projekt (Kap. 9.5.6) für das Praxisprojekt vorgesehenen Verfeinerungen umgesetzt ([3.8](#38-verfeinerungen-des-modells)),
2. jede Bewertung **stichtagsgenau** durchführt, also ausschließlich mit Informationen, die am Stichtag
   öffentlich waren,
3. den Rechenweg **lückenlos offenlegt**: jede Zahl mit Quelle, Formel und Rechnung,
4. jede Bewertung mit ihren Eingaben **unveränderlich speichert**, sodass sie später reproduzierbar ist,
5. den fairen Wert **im Zeitverlauf** und **im Branchenvergleich** darstellt,
6. die Frage „**Soll ich investieren?**“ auf einer Seite mit wenigen, aussagekräftigen Diagrammen beantwortet
   (Investment-Check, [3.7](#37-investment-check)).

**Nicht Teil der Arbeit** sind Echtzeitdaten, eine Kursprognose, eine Anlageempfehlung und qualitative
Informationen wie Nachrichten. Die Prognosegüte wird nur in einem Rückblick über alle
S&P-500-Unternehmen geprüft (1, 3 und 5 Jahre, [5.5](#55-systematischer-rückblick)). Die angezeigte
Einstufung („Kaufen“ … „Nicht kaufen“) und das Gesamturteil des Investment-Checks sind Modellindikationen auf
Basis von Finanzzahlen, keine Empfehlung. Die Anwendung ist ein Prototyp für den
lokalen Betrieb.

---

## 2 Grundlagen

### 2.1 Finanzwirtschaftliche Grundlagen

**Discounted-Cashflow-Verfahren (DCF).** Der Wert eines Vermögensgegenstands entspricht dem Barwert der
Zahlungen, die er künftig erwirtschaftet, abgezinst mit einem Satz, der ihr Risiko widerspiegelt
(vgl. Damodaran 2025). Das Modell schreibt die Zahlungen über einen expliziten Zeitraum von zehn Jahren
fort und fasst alle späteren Jahre in einem Restwert (Terminal Value) zusammen.

**Free Cashflow to the Firm (FCFF).** Zahlungsüberschuss, der allen Kapitalgebern zusteht, also nach Steuern
und nach den Investitionen, die für das Wachstum nötig sind:

$$
\text{FCFF} = \text{EBIT}\,(1-t) - (\text{CapEx} - \text{Abschreibungen} + \Delta\text{Working Capital})
$$

Der FCFF wird mit dem gewichteten Kapitalkostensatz (WACC) abgezinst. Das Ergebnis ist der Unternehmenswert;
nach Abzug der Schulden und Zuzug der liquiden Mittel ergibt sich der Wert des Eigenkapitals.

**Free Cashflow to Equity (FCFE).** Bei Banken und Versicherungen sind Fremdkapital und Reinvestition nicht
sinnvoll vom operativen Geschäft zu trennen. Hier wird direkt der Zahlungsstrom an die Eigentümer bewertet,
näherungsweise als Dividenden plus Netto-Aktienrückkäufe, abgezinst mit den Eigenkapitalkosten
(vgl. Damodaran 2025).

**Trailing Twelve Months (TTM).** Summe der letzten vier veröffentlichten Quartale. Da Unternehmen ihr
Geschäftsjahr unterschiedlich legen (Apple endet Ende September, JPMorgan Ende Dezember), macht erst die
TTM-Summe Werte verschiedener Unternehmen zum selben Stichtag vergleichbar. Bestandsgrößen der Bilanz werden
nicht summiert, sondern zum letzten Quartalsende gelesen.

**Capital Asset Pricing Model (CAPM).** Die Eigenkapitalkosten setzen sich aus dem risikolosen Zins und einer
Risikoprämie zusammen, die mit dem Beta der Aktie skaliert wird:

$$
k_E = r_f + \beta \cdot \text{ERP}
$$

- **Risikoloser Zins $r_f$:** Rendite zehnjähriger US-Staatsanleihen (FRED-Reihe DGS10).
- **Marktrisikoprämie (ERP):** Mehrrendite, die Anleger für Aktien gegenüber Staatsanleihen verlangen; hier
  die implizite Prämie nach Damodaran (o. J. a), jährlich zum Jahresende veröffentlicht.
- **Beta $\beta$:** Maß dafür, wie stark eine Aktie mit dem Gesamtmarkt schwankt. Ein Beta von 1,24 bedeutet,
  dass die Aktie im Mittel um 1,24 % steigt oder fällt, wenn der Markt um 1 % steigt oder fällt.

**Bottom-up-Beta.** Das Beta einer einzelnen Aktie ist aus wenigen Jahren Kursdaten nur ungenau zu schätzen.
Damodaran verwendet deshalb den Durchschnitt vergleichbarer Unternehmen, denn deren Schätzfehler gleichen sich
aus (vgl. Damodaran 2025). Weil Schulden das Risiko für die Aktionäre erhöhen, wird jedes Beta zuerst um die
Verschuldung bereinigt und das Ergebnis danach mit der eigenen Verschuldung wieder belastet ($D/E$: Schulden
zum Börsenwert des Eigenkapitals, $t$: Steuersatz):

$$
\beta_u = \frac{\beta}{1 + (1-t)\,D/E},
\qquad
\beta_{\text{bottom-up}} = \tilde\beta_u \cdot \big(1 + (1-t)\,D/E_{\text{eigen}}\big)
$$

$\tilde\beta_u$ ist der Median der bereinigten Betas der Vergleichsunternehmen. Bei Banken entfällt die
Bereinigung, weil Schulden dort Teil des Geschäfts sind.

**Synthetisches Rating.** Für die Fremdkapitalkosten wird das Verhältnis von EBIT zu Zinsaufwand
(Zinsdeckungsgrad, ICR) einer Ratingklasse zugeordnet. Zu jeder Klasse veröffentlicht Damodaran (o. J. b) einen
Risikoaufschlag (Default Spread) auf den risikolosen Zins.

**Terminal Value.** Restwert aller Cashflows nach dem Prognosezeitraum als ewige Rente mit konstantem
Wachstum (Gordon-Growth-Modell). Er macht bei reifen Unternehmen typischerweise den größten Teil des
Gesamtwerts aus, weshalb seine Annahmen (Dauerwachstum, Kapitalkosten der stabilen Phase) besonders kritisch
sind.

**Normalisierung.** Weicht das letzte Jahr von einem normalen Jahr ab (Krise, Sondereffekt, ungewöhnlich hohe
Investitionen), bewertet Damodaran nicht dieses Ausnahmejahr, sondern Durchschnitte über mehrere Jahre,
bevorzugt von Verhältniszahlen wie Kapitalrendite und Reinvestitionsquote (vgl. Damodaran o. J. c; Damodaran 2025).

**Kapitalisierung von Forschung und Entwicklung (F&E).** In der Rechnungslegung ist F&E Aufwand des laufenden
Jahres, wirtschaftlich aber eine Investition in künftiges Wachstum. Damodaran behandelt sie deshalb wie eine
Sachinvestition: Der Aufwand wird über eine Nutzungsdauer von $n$ Jahren linear abgeschrieben. Der noch nicht
abgeschriebene Teil ist ein Vermögenswert und gehört zum investierten Kapital (vgl. Damodaran 2025). Mit
$R_{-k}$ als F&E-Aufwand von vor $k$ Jahren ($R_0$ = laufendes Jahr):

$$
\text{Forschungsvermögen} = \sum_{k=0}^{n-1} R_{-k}\cdot\frac{n-k}{n},
\qquad
\text{Abschreibung} = \sum_{k=1}^{n} \frac{R_{-k}}{n}
$$

Gewinn und Reinvestition steigen dadurch um denselben Betrag (F&E − Abschreibung); der Free Cashflow bleibt
gleich, aber Kapitalrendite, Reinvestitionsquote und damit das Wachstum werden richtig gemessen. Die
Nutzungsdauer $n$ hängt von der Branche ab: Damodaran (o. J. d) ordnet jeder Branche 2, 3, 5 oder 10 Jahre zu,
z. B. Software 3, Halbleiter 5 und Pharma 10 Jahre.

**Effektiver und gesetzlicher Steuersatz.** Der effektive Steuersatz (Steueraufwand ÷ Ergebnis vor Steuern)
liegt oft unter dem gesetzlichen, etwa durch Auslandsgewinne oder Verlustvorträge. Auf Dauer lassen sich solche
Vorteile nicht halten; Damodaran lässt den Satz deshalb bis zur stabilen Phase auf den gesetzlichen (marginalen)
Satz steigen (vgl. Damodaran 2025). In den USA beträgt der Körperschaftsteuersatz des Bundes seit 2018 21 %,
davor 35 %.

**Wertschaffung.** Wachstum erhöht den Wert eines Unternehmens nur, wenn die Rendite auf das investierte
Kapital (ROC) über den Kapitalkosten (WACC) liegt; liegt sie darunter, vernichtet jeder reinvestierte Dollar
Wert (vgl. Koller et al. 2020; Damodaran 2024). Bei Banken tritt an diese Stelle der Vergleich von
Eigenkapitalrendite (ROE) und Eigenkapitalkosten.

**Durchschnittliche Wachstumsrate (CAGR).** Gleichmäßiges jährliches Wachstum, das von einem Anfangs- zu einem
Endwert führt:

$$
\text{CAGR} = \left(\frac{\text{Endwert}}{\text{Anfangswert}}\right)^{1/n} - 1
$$

Sie ist nur für positive Anfangs- und Endwerte definiert.

**Ausschüttung an die Aktionäre.** Dividenden plus Netto-Aktienrückkäufe. Rückkäufe geben ebenfalls Geld an
die Aktionäre zurück, weil jede verbleibende Aktie danach einen größeren Anteil am Unternehmen hat. Dauerhaft
tragfähig ist eine Ausschüttung, die aus dem Free Cashflow bezahlt wird.

**Unternehmenstypen.** Damodaran unterscheidet Unternehmen nach ihrer Lebenszyklusphase. Das WI-Projekt
ordnet jedes Unternehmen anhand von Branche, Umsatzwachstum, EBIT und FCFF einem Typ zu (Financial, Young
Growth, Growth, Mature, Declining, Unclassified; Abb. 4.1). Der Typ bestimmt den Bewertungspfad.

**Look-ahead-Bias.** Verzerrung, die entsteht, wenn in eine historische Analyse Informationen einfließen, die
zum betrachteten Zeitpunkt noch nicht verfügbar waren. Börsennotierte US-Unternehmen müssen ihren
Quartalsbericht (Form 10-Q) spätestens 40 Tage und ihren Jahresbericht (Form 10-K) spätestens 60 Tage nach
Periodenende bei der SEC einreichen (große, beschleunigt berichtende Unternehmen; vgl. SEC o. J.). Bis dahin
sind die Zahlen dem Markt unbekannt.

### 2.2 Statistische Grundlagen

**Lineare Regression nach der Methode der kleinsten Quadrate.** Das Beta wird als Steigung der
Regressionsgeraden der Aktienrenditen $y_t$ auf die Marktrenditen $x_t$ geschätzt:

$$
y_t = \alpha + \beta\,x_t + \varepsilon_t,
\qquad
\hat\beta = \frac{\sum_t (x_t-\bar x)(y_t-\bar y)}{\sum_t (x_t-\bar x)^2}
$$

**Standardfehler der Steigung.** Gibt an, wie genau das Beta geschätzt ist. Mit $n$ Beobachtungen und den
Residuen $e_t$:

$$
\text{SE}(\hat\beta) = \sqrt{\frac{\sum_t e_t^2 / (n-2)}{\sum_t (x_t-\bar x)^2}}
$$

Ein Beta von 1,24 mit einem Standardfehler von 0,14 bedeutet grob, dass der wahre Wert mit etwa 95 %
Wahrscheinlichkeit zwischen 0,96 und 1,52 liegt. Diese Unsicherheit ist der Grund für das Bottom-up-Beta
([3.4](#34-kapitalkosten-und-beta)) und für die Sensitivitätsanalyse in der Anwendung.

**Bestimmtheitsmaß $R^2$.** Anteil der Schwankung der Aktienrendite, der durch den Markt erklärt wird
(0 = gar nicht, 1 = vollständig).

**Median.** Mittlerer Wert einer sortierten Reihe. Er reagiert, anders als das arithmetische Mittel, kaum auf
einzelne Ausreißer und wird deshalb für die Fremdkapitalquote der Branche verwendet: Ein einzelnes extrem
verschuldetes Unternehmen soll die Zielkapitalstruktur nicht verschieben.

### 2.3 Technologische Grundlagen

| Technologie | Einsatz | Begründung |
|---|---|---|
| **Python** | gesamte Anwendung | verbreitet im Finanz- und Datenbereich; mit `pymongo`, `pandas` und `pytest` stehen alle benötigten Bibliotheken bereit |
| **MongoDB** | Datenhaltung | Die Rohdaten liegen als JSON vor; ein dokumentorientiertes Schema übernimmt sie ohne Umbau. Bewertungen mit verschachtelten Ergebnissen (Projektion, Terminal Value) lassen sich als ein Dokument speichern |
| **Streamlit** | Oberfläche | Webanwendung direkt aus Python, ohne eigenes Frontend; geeignet für einen Prototyp, bei dem Rechenlogik und Erklärung im Vordergrund stehen |
| **Plotly** | Diagramme | interaktiv (Zoom, Tooltip, Klick auf Punkte); Wasserfall-, Tornado-, Punkt- und kombinierte Diagramme ohne Zusatzbibliotheken |
| **mongomock** | Integrationstests | MongoDB-Ersatz im Arbeitsspeicher mit derselben Schnittstelle wie `pymongo`; die Tests prüfen den Weg von der Abfrage bis zur Speicherung ohne laufende Datenbank |
| **Docker / Docker Compose** | Betrieb | Anwendung und Datenbank laufen in Containern mit festen Versionen; ein Befehl startet beides auf jedem Rechner gleich |
| **pytest** | Tests | Standardwerkzeug für automatisierte Tests in Python |

Einrichtung und Verwendung folgen den Dokumentationen der Hersteller (vgl. Docker Inc. o. J.; MongoDB, Inc. o. J.;
Snowflake Inc. o. J.).

### 2.4 Datengrundlage

Alle Daten liegen als Dateien vor (vgl. Financial Modeling Prep o. J.; Federal Reserve Bank of St. Louis o. J.;
Damodaran o. J. a, b). Die Anwendung ruft keine API auf; der Datenstand ist damit fest und jede Bewertung
reproduzierbar.

| Quelle | Datei(en) | Inhalt | Verwendung |
|---|---|---|---|
| Financial Modeling Prep (FMP), ZIP-Export | `{Ticker}_IncomeStatement.json` | Gewinn- und Verlustrechnung je Quartal | Umsatz, EBIT, Steuern, Zinsen, Abschreibungen, F&E-Aufwand, Aktienanzahl, Einreichungsdatum |
| | `{Ticker}_CashflowStatement.json` | Kapitalflussrechnung je Quartal | CapEx, Working Capital, Dividenden, Aktienrückkäufe |
| | `{Ticker}_BalanceSheet.json` | Bilanz je Quartal | Eigenkapital, Schulden, liquide Mittel, Wertpapiere |
| | `{Ticker}_eod_prices.json` | Tagesschlusskurse | Kurs am Stichtag, Beta-Regression |
| | `{Ticker}_Profile.json` | Stammdaten | Name, Sektor, Branche (Nutzungsdauer der F&E), Ersatz-Beta |
| | `^GSPC.json` | Tageskurse des S&P 500 | Marktrendite für die Beta-Regression |
| | `sp_500_constituents_historical_*.json` | Aufnahmen und Entfernungen im S&P 500 | Mitglieder des S&P 500 am Stichtag |
| FRED (Federal Reserve Bank of St. Louis) | `RiskFreeRate (1960-2026).xlsx` | DGS10, täglich | risikoloser Zins |
| Damodaran Online | `ERP-Excel (1960-2025).xlsx` | implizite Marktrisikoprämie, jährlich | Eigenkapitalkosten |
| | `ICR_Tabellen (1999-2026).xlsx` | Zinsdeckung → Rating → Aufschlag, jährlich | Fremdkapitalkosten |

Auszug aus einem Quartalsdokument der GuV (Apple, Quartal bis 29.06.2024, gekürzt; nur die verwendeten Felder):

```json
{
  "date": "2024-06-29", "symbol": "AAPL", "period": "Q3", "calendarYear": "2024",
  "fillingDate": "2024-08-02",
  "revenue": 85777000000, "operatingIncome": 25352000000,
  "incomeBeforeTax": 25494000000, "incomeTaxExpense": 4046000000,
  "interestExpense": 0, "depreciationAndAmortization": 2850000000,
  "researchAndDevelopmentExpenses": 8006000000,
  "weightedAverageShsOutDil": 15348175000
}
```

FMP liefert Kapitalflüsse mit Vorzeichen aus Sicht des Unternehmens (Investitionen negativ, Zunahme des
Working Capital als negativer Zahlungseffekt). Die Anwendung dreht diese Vorzeichen in `pipeline/inputs.py` um
(siehe [4.5](#45-module-im-einzelnen)).

---

## 3 Konzeption

### 3.1 Vorgehen

Die Entwicklung erfolgte iterativ. Zuerst entstand die reine Rechenlogik als Python-Modul ohne Datenbank und
wurde mit den Rechenbeispielen des WI-Projekts (Apple, JPMorgan Chase) bis auf Rundungsdifferenzen (unter 0,1 %) abgeglichen. 
Darauf aufbauend folgten Datenimport, Stichtagsabfragen, Speicherung und schließlich die Oberfläche. Nach jeder
Iteration wurden die WI-Werte erneut geprüft. Ein abschließendes Review deckte auf, dass die erste Fassung
Informationen nach dem Stichtag verwendete; die daraus abgeleiteten Korrekturen sind in
[3.2](#32-stichtagsprinzip) beschrieben (Modellversion 1.1.0). Die Auswertung des Verlaufs zeigte danach, dass ein einzelnes
Basisjahr den fairen Wert stark springen lässt; damit wurden die im WI-Projekt geplanten Verfeinerungen vordringlich
(Version 2.0.0 bis 2.2.0, [3.8](#38-verfeinerungen-des-modells)). Es folgten Bottom-up-Beta (2.3.0), Kapitalrendite bei
negativem Kapital (2.4.0), Normalisierung zyklischer Unternehmen (2.5), Leasing und Minderheitsanteile (2.5.5) sowie nach einem
Abgleich mit dem Buch „The Little Book of Valuation“ (15.12.2026) Wachstumsdeckel und Nicht-Banken (2.6.0), Dividendenmodell
und Umsatzmethode (2.7.0) und normalisierter Gewinn bei Verlust im Eigenkapitalpfad (2.7.1). Alle Versionen stehen in
[docs/methodik.md](docs/methodik.md), Abschnitt 11. Maßgeblich ist 2.7.1.

### 3.2 Stichtagsprinzip

Leitregel der Umsetzung: **Eine Bewertung zum Stichtag verwendet für jede Größe den neuesten Stand, der an
diesem Tag öffentlich bekannt war.** Spätere Werte werden nicht weggelassen, sondern durch den zuletzt
bekannten Stand ersetzt.

| Größe | Regel | Begründung |
|---|---|---|
| Quartalszahlen | Ein Quartal zählt ab dem Tag, an dem der Bericht **bei der SEC eingereicht** wurde (`filing_date`). Fehlt das Datum oder ist es unplausibel (weniger als 10 Tage nach Quartalsende), gilt die Ersatzregel 45 Tage nach Quartalsende | Das Einreichungsdatum ist der späteste Zeitpunkt, zu dem die Zahlen öffentlich waren. Eine feste Frist wäre ungenau: Jahresberichte wurden in 70,6 % der Fälle später als 45 Tage nach Periodenende eingereicht (Auswertung von 40.451 Quartalen seit 2015) |
| Aktienkurs | letzter Schlusskurs am oder vor dem Stichtag, höchstens 10 Tage alt | Wochenenden und Feiertage; ältere Kurse deuten auf eine nicht mehr gehandelte Aktie |
| Risikoloser Zins | DGS10 am oder vor dem Stichtag | täglich veröffentlicht |
| Marktrisikoprämie | Wert des **Vorjahres** | Der Wert „Jahr X“ beschreibt den Stand 31.12.X und erscheint erst im Januar X+1 |
| Bonitätstabelle | Fassung des Stichtagsjahres | wird zu Jahresbeginn veröffentlicht |
| Beta | Regressionen über die 60 Monate **vor** dem Stichtag, für das Unternehmen und alle Vergleichsunternehmen | Das Beta im FMP-Profil ist ein heutiger Wert |
| Vergleichsunternehmen | Mitglieder des S&P 500 **am Stichtag** | vermeidet Survivorship-Bias im Branchenmedian |

Beispiel Apple zum 16.10.2024: Der Bericht für das Quartal bis 28.09.2024 wurde am 01.11.2024 eingereicht und
bleibt deshalb außen vor. Das Basisjahr umfasst die vier Quartale 30.09.2023 bis 29.06.2024 (letzter Bericht
eingereicht am 02.08.2024). Bei einer Bewertung ab dem 01.11.2024 ist das Quartal enthalten. Der Verlauf
bewertet jedes Unternehmen genau an den Tagen, an denen ein neuer Bericht eingereicht wurde.

### 3.3 Bewertungsablauf

Eine Bewertung läuft in folgenden Schritten ab:

1. **Eingabe:** Unternehmen und Stichtag.
2. **Daten zum Stichtag laden:** Quartale (bis zu 15 Jahre), Bilanz, Kurs, Zins, Marktrisikoprämie und die Kurse der
   Vergleichsunternehmen, jeweils nur mit dem Stand, der am Stichtag bekannt war.
3. **Pfad wählen:**
   - Bank, Versicherer oder Vermögensverwalter: **FCFE-Pfad** (Jahresüberschuss, Ausschüttung, Eigenkapitalrendite).
   - REIT oder regulierter Versorger: **Dividendenmodell** (ebenfalls Eigenkapitalpfad, bewertet über die Ausschüttungen).
   - Umsatzwachstum nachhaltig über 20 % und nicht zyklisch: **Umsatzmethode** (FCFF mit Umsatzprojektion).
   - alle übrigen: **FCFF-Pfad** (EBIT nach Steuern, Reinvestition, Kapitalrendite, mit kapitalisierter F&E).
4. **Basisjahr normalisieren:** über 5 Jahre, bei zyklischen Unternehmen über 10 Jahre; daraus Startwachstum und stabile Phase
   (Dauerwachstum mindestens 0 %).
5. **Kapitalkosten:** Bottom-up-Beta und CAPM; im FCFF-Pfad zusätzlich synthetisches Rating und WACC, im Eigenkapitalpfad
   nur die Eigenkapitalkosten.
6. **Projektion:** 10 Jahre mit linearer Konvergenz zur stabilen Phase.
7. **Terminal Value** nach dem Gordon-Wachstumsmodell.
8. **Abzinsen:** Barwert, Brücke zum Eigenkapital, Wert je Aktie.
9. **Abweichung vom Kurs und Indikation** („Kaufen“ bis „Nicht kaufen“).
10. **Speichern** in drei Phasen: `raw_data`, `computed_inputs`, `dcf_results`.

Die Rechenschritte des FCFF-Pfads (Formelnummern aus dem WI-Projekt; *kursiv*: Verfeinerungen nach
[3.8](#38-verfeinerungen-des-modells)):

| Schritt | Formel | Nr. |
|---|---|---|
| Steuersatz | Steueraufwand ÷ Ergebnis vor Steuern, begrenzt auf 0–99 %; *läuft in zehn Schritten auf den gesetzlichen Satz* | 3.3 |
| FCFF | EBIT (1 − t) − (CapEx − Abschreibungen + ΔWC) | 3.6 |
| *Netto-Investition Forschung* | *F&E-Aufwand − Abschreibung der kapitalisierten F&E* | – |
| Investiertes Kapital | Eigenkapital + Schulden − liquide Mittel (Vorjahr) *+ Forschungsvermögen* | 3.5 |
| Kapitalrendite (ROC) | (EBIT (1 − t) *+ Netto-Investition Forschung*) ÷ investiertes Kapital | 3.1 |
| Reinvestitionsquote | (CapEx − Abschreibungen + ΔWC *+ Netto-Investition Forschung*) ÷ Gewinn wie in der Zeile darüber | 3.4 |
| *Normalisierung* | *ROC = Σ Gewinn ÷ Σ Kapital, Reinvestitionsquote = Σ Reinvestition ÷ Σ Gewinn über fünf Jahre* | – |
| Fundamentales Wachstum | Reinvestitionsquote × ROC | 3.2 |
| WACC | $w_E k_E + w_D k_D (1-t)$ mit Eigenkapital zum Börsenwert | 2.4, 3.15 |
| Unternehmenswert | Σ Barwerte der FCFF + Barwert des Terminal Value | 3.25 |
| Eigenkapitalwert | Unternehmenswert + liquide Mittel und Wertpapiere − Schulden | 3.26 |
| Wert je Aktie | Eigenkapitalwert ÷ verwässerte Aktien | 3.27 |

### 3.4 Kapitalkosten und Beta

**Beta.** Im WI-Projekt stammte das Beta aus dem FMP-Profil. Dieser Wert ist jedoch der heutige und wäre an
einem historischen Stichtag unbekannt gewesen. Die Anwendung schätzt Betas deshalb für jeden Stichtag neu:

1. Schlusskurs am letzten Handelstag jedes Monats, für die Aktie und für den S&P 500 (^GSPC).
2. Monatsrenditen, nur wenn auch der Vormonat vorliegt (keine Rendite über Datenlücken hinweg).
3. Die letzten **60 vollständigen Monate vor dem Monat des Stichtags**. Damodaran empfiehlt zwei bis fünf
   Jahre (vgl. Damodaran 2025); fünf Jahre Monatsdaten sind die übliche Wahl von Datenanbietern.
4. Regression nach [2.2](#22-statistische-grundlagen); ausgewiesen werden Beta, Standardfehler und $R^2$.

Liegen weniger als 36 Monate vor (junge Börsennotierung), weicht die Anwendung auf das Profil-Beta aus und
kennzeichnet dies im Rechenweg ausdrücklich. Beide Kursreihen sind Kursreihen ohne Dividenden, damit
Aktien- und Marktrendite gleich gemessen werden.

**Bottom-up-Beta** (seit 2.3.0, [2.1](#21-finanzwirtschaftliche-grundlagen)). Verwendet wird nicht das Beta
der eigenen Aktie, sondern das der Vergleichsgruppe:

5. Vergleichsgruppe sind die Mitglieder des S&P 500 am Stichtag aus derselben Branche (FMP-Profil); liefern
   dort weniger als fünf Unternehmen ein Beta, derselbe Sektor. Apple ist in „Consumer Electronics“ allein,
   für Apple gilt deshalb der Sektor Technology.
6. Für jedes Vergleichsunternehmen die Regression nach Schritt 1–4, bereinigt um seine Verschuldung am Stichtag
   (Schulden zum Börsenwert, gesetzlicher Steuersatz). Davon der **Median**, damit einzelne Ausreißer nicht
   zählen.
7. Mit der eigenen Verschuldung zurückgerechnet. Bei Banken entfällt die Bereinigung; dort gilt der Median der
   Betas direkt.

Das Beta der eigenen Aktie steht im Rechenweg weiter zum Vergleich. Liefert auch der Sektor weniger als fünf
Betas, gilt das eigene. Ein manuell vorgegebenes Beta (nur über die Kommandozeile, Option `--beta`) hat Vorrang.

**Fremdkapitalkosten.** $(r_f + \text{Default Spread}) \cdot (1-t)$ mit dem gesetzlichen Steuersatz $t$, denn
Zinsen mindern die Steuer zum Grenzsteuersatz. Weist ein Unternehmen keinen Zinsaufwand aus, 
wird die beste Ratingklasse angenommen (Ersatzregel aus Kap. 7.2 des WI-Projekts).

**Kapitalstruktur der stabilen Phase.** Median der Fremdkapitalquote aller Unternehmen desselben Sektors, die
am Stichtag im S&P 500 waren:

$$
\text{FK-Quote} = \frac{\text{Schulden}}{\text{Börsenwert} + \text{Schulden}}
$$

Sind weniger als fünf Vergleichsunternehmen mit vollständigen Daten vorhanden, wird die eigene FK-Quote
verwendet.

### 3.5 Wachstum, Konvergenz und Terminal Value

**Startwachstum.** Fundamentales Wachstum = Reinvestitionsquote × Kapitalrendite (FCFE: einbehaltener Gewinn ×
Eigenkapitalrendite). Beide Größen werden über die letzten **fünf Jahre** normalisiert (Summen über die letzten
20 bekannten Quartale, in Jahresblöcken):

$$
\text{Reinvestitionsquote} = \frac{\sum \text{Reinvestition}}{\sum \text{Gewinn}},
\qquad
\text{Kapitalrendite} = \frac{\sum \text{Gewinn}}{\sum \text{Kapital des Vorjahres}}
$$

Die Summen gewichten große Jahre stärker und vertragen einzelne Verlustjahre (ein Verlustjahr zählt mit
Steuersatz 0). Die *Höhe* des Gewinns stammt weiterhin aus den letzten vier Quartalen; normalisiert wird nur,
wie viel davon reinvestiert wird und mit welcher Rendite. Liegen weniger als drei Jahre vor, rechnet das Modell
wie im WI-Projekt mit dem einzelnen Basisjahr (und weicht bei nicht positivem Wachstum auf das historische
Umsatz- bzw. Gewinnwachstum aus). Die Obergrenze von **15 %** bleibt als Sicherheitsnetz bestehen, greift nach
der Normalisierung aber nur noch selten. Fällt das Startwachstum negativ aus, wird das Dauerwachstum auf
**0 %** angehoben, damit ein Unternehmen im Modell nicht bis in alle Ewigkeit schrumpft (`MIN_STABLE_GROWTH`).

**Projektion.** Je Jahr $t$ wird der Umsatz mit dem Wachstum fortgeschrieben; der Steuersatz läuft linear vom
effektiven zum gesetzlichen Satz:

$$
\text{FCFF}_t = \text{Umsatz}_t \cdot \big(\text{EBIT-Marge}\cdot(1-t_t) + m_R\big)\cdot(1-\text{Reinvestitionsquote}_t)
$$

$m_R$ ist die Netto-Investition in Forschung und Entwicklung je Dollar Umsatz im Basisjahr (F&E-Marge).

**Stabile Phase.** Nach zehn Jahren wächst das Unternehmen mit der Gesamtwirtschaft:

$$
g_{\text{stabil}} = \max\big(0,\ \min(r_f,\ g_{\text{start}})\big),
\qquad
\text{ROC}_{\text{stabil}} = \min(\text{ROC},\ \text{WACC}_{\text{stabil}} + 5\,\%),
\qquad
\beta_{\text{stabil}} = 1
$$

Die Überrendite der stabilen Phase wird an denselben Kapitalkosten gemessen, mit denen der Terminal Value
abgezinst wird (seit 2.2.0; im FCFE-Pfad entsprechend an den Eigenkapitalkosten der stabilen Phase). Im
WI-Rechenweg war es der heutige WACC (3.17); da der WACC der stabilen Phase meist niedriger ist, lag die
unterstellte ewige Überrendite dort etwas über den beabsichtigten 5 %-Punkten.

**Lineare Konvergenz.** Wachstum, Reinvestitionsquote und Steuersatz bewegen sich in zehn gleichen Schritten
vom Start- auf den Zielwert (5.1). So entsteht kein Sprung zwischen Prognosezeitraum und Terminal Value.

**Terminal Value.**

$$
TV_{10} = \frac{\text{FCFF}_{11}}{\text{WACC}_{\text{stabil}} - g_{\text{stabil}}}
$$

Ist $\text{WACC}_{\text{stabil}} \le g_{\text{stabil}}$, ist der Terminal Value nicht definiert und die
Bewertung bricht mit einer Meldung ab, statt eine sinnlose Zahl auszugeben.

### 3.6 Modellindikation

Die Abweichung des fairen Werts vom Kurs wird überall in der Anwendung gleich berechnet:

$$
\text{Abweichung} = \frac{\text{fairer Wert} - \text{Kurs}}{\text{Kurs}}
$$

| Abweichung | Indikation (Tab. 6.3) |
|---|---|
| ≥ +20 % | Kaufen – Sicherheitsmarge > 20 % |
| 0 bis +20 % | Beobachten/Halten – leicht unterbewertet |
| −20 bis 0 % | Beobachten/Halten – leicht überbewertet |
| < −20 % | Nicht kaufen – deutlich überbewertet |

Wertband und Verlauf auf dem Investment-Check, der Rechenweg, die Bewertungsübersicht und das gespeicherte Ergebnis
verwenden dieselbe Formel und dieselbe Grenze (`SIGNAL_THRESHOLD = 0.20`).

### 3.7 Investment-Check

Der faire Wert beantwortet nur, ob eine Aktie **günstig** ist. Ob sich eine Investition lohnt, hängt auch von
der **Qualität** des Unternehmens ab. Bei Damodaran steckt diese Qualität bereits in den Eingaben der Bewertung
(Wachstum, Kapitalrendite, Risiko); er verlangt aber, dass hinter jeder Zahl eine schlüssige „Geschichte“ des
Unternehmens steht und die Zahlen diese Geschichte stützen (vgl. Damodaran 2017). Die Startseite macht diese
Verbindung sichtbar: Sie prüft sechs Kriterien und vergibt je Kriterium eine Ampel. Alle Grenzen sind Annahmen dieser Arbeit und an einer Stelle gesammelt (`domain/scorecard.py`):

| Kriterium | Frage | Grün | Rot | Grundlage |
|---|---|---|---|---|
| Bewertung | Ist die Aktie günstig? | Abweichung ≥ +20 % | Abweichung < −20 % | Tab. 6.3 des WI-Projekts |
| Wachstum | Wächst das Unternehmen? | Umsatz-CAGR (5 J.) ≥ Dauerwachstum + 2 %-Punkte und Cashflow-CAGR ≥ Dauerwachstum | Umsatz schrumpft | Wachstum über der Gesamtwirtschaft |
| Profitabilität | Verdient es gut? | ROC ≥ WACC + 2 %-Punkte (Banken: ROE gegen Eigenkapitalkosten) | ROC < WACC | Wertschaffung, [2.1](#21-finanzwirtschaftliche-grundlagen) |
| Finanzielle Stabilität | Ist es solide finanziert? | synthetisches Rating A− oder besser | schlechter als BBB | Damodaran (o. J. b); bei Banken nicht bewertet |
| Ausschüttung | Was kommt bei den Aktionären an? | Ausschüttung der letzten 5 Jahre ≤ Free Cashflow | > 125 % des Free Cashflows oder Free Cashflow negativ | Tragfähigkeit der Ausschüttung |
| Branche | Wie steht es im Vergleich? | in ≥ 60 % der Kennzahlen besser als der Branchenmedian | < 40 % | S&P-500-Mitglieder des Sektors am Stichtag |

Alles dazwischen ist gelb. Fehlen Daten oder ist ein Kriterium nicht anwendbar, wird es grau und nicht
gewertet.

**Gesamturteil.** Preis und Qualität werden getrennt betrachtet, denn ein ausgezeichnetes Unternehmen ist zu
einem überhöhten Preis kein gutes Investment. Als *stark* gilt die Qualität, wenn mindestens die Hälfte der
bewerteten Qualitätskriterien grün und keines rot ist. Daraus ergeben sich sechs Urteile:

| Bewertung | Qualität stark | Qualität mit Schwächen |
|---|---|---|
| grün | Attraktiv: gutes Unternehmen zu einem günstigen Preis. | Günstig bewertet – aber das Unternehmen zeigt Schwächen. |
| gelb | Gutes Unternehmen zu einem fairen Preis – ohne Sicherheitsabstand. | Fair bewertet, mit Schwächen – eher abwarten. |
| rot | Ausgezeichnetes Unternehmen – aber zum aktuellen Kurs zu teuer. | Zu teuer und mit Schwächen – kein Kauf. |

Auch die Kennzahlen des Investment-Checks folgen dem Stichtagsprinzip: Es zählen nur Geschäftsjahre und
Quartale, die am Stichtag veröffentlicht waren.

**Warum hat sich ein Wert verändert?** Fährt man mit der Maus über eine Säule oder einen Punkt der Grafiken 2
bis 5, erklärt ein Tooltip die Veränderung zum Vorjahr mit Zahlen, in zwei Stufen: Erstens, welcher Baustein den
Wert bewegt hat – beim Free Cashflow EBIT, Steuern, Investitionen, Abschreibungen und Working Capital, nach Größe
sortiert; bei der Kapitalrendite Gewinn und Kapital; bei Kasse und Schulden Cashflow, Ausschüttung und Übriges;
bei der Ausschüttung, ob der Cashflow sie deckt und ob eine Lücke aus der Kasse oder mit neuen Schulden bezahlt
wurde. Zweitens eine Ebene tiefer: das EBIT als Umsatz × Marge. Beispiel Apple 2018: Der Free Cashflow stieg um
51,5 Mrd. \$, davon 39,7 Mrd. \$ aus dem Working Capital (34,6 Mrd. \$ freigesetzt statt 5,0 Mrd. \$ gebunden)
und 9,5 Mrd. \$ aus dem EBIT – fast nur durch mehr Umsatz (+16 %) bei gleicher Marge. Die Beiträge ergeben
zusammen genau die Veränderung. Die Ursachen dahinter (z. B. ein neues Produkt oder eine Steuerreform) stehen
nicht in den Zahlen, sondern im Text der Geschäftsberichte ([methodik.md, 9.3](docs/methodik.md#93-erklärungen-im-tooltip)).
Dieselbe Erklärung steht unter jeder dieser Grafiken in einem aufklappbaren Bereich „Warum hat sich … verändert?
(2015–2023)“: je Geschäftsjahr ein Satz mit dem wichtigsten Grund, z. B. „2018: 90,1 Mrd. \$ (+133 %) – stieg um
51,5 Mrd. \$, vor allem durch das Working Capital (+39,7 Mrd. \$; 34,6 Mrd. \$ freigesetzt, Vorjahr 5,0 Mrd. \$
gebunden).“ So sind alle Jahre auf einen Blick lesbar, auch ohne Maus, in Screenshots und im Ausdruck. Beträge
stehen in Tooltip, Satz und über den Säulen immer mit Einheit, ab 1 Mrd. \$ in Mrd. \$ mit einer
Nachkommastelle, darunter in Mio. \$; sie werden abgeschnitten, nicht gerundet (1,99 → 1,9; Vorgabe des
Betreuers). Wie die Zahlen entstehen, zeigt [3.10](#310-herkunft-der-erklärungen).

**Bewertungsübersicht.** Eine eigene Seite bewertet alle Mitglieder des S&P 500 an einem frei wählbaren
Stichtag mit demselben Modell und teilt sie nach der Abweichung zwischen fairem Wert und Kurs ein, mit
denselben Grenzen wie die Indikation (±20 %, Tab. 6.3): unterbewertet, fair bewertet (leicht unter- bzw.
überbewertet), überbewertet und nicht bewertbar (mit Grund). Sie zeigt bewusst keine Kaufliste, sondern nur
die Einordnung durch das Modell; wie wenig diese über das Folgejahr aussagt, zeigt
[5.5](#55-systematischer-rückblick).

### 3.8 Verfeinerungen des Modells

Das WI-Projekt bezeichnet seine Vereinfachungen ausdrücklich als vorläufig und nennt in Kap. 9.5.6 sechs
Verfeinerungen, die für das Praxisprojekt vorgesehen sind. Dringlich wurden sie, als der Verlauf über zehn
Jahre zeigte, dass der faire Wert mit einem einzigen Basisjahr von Quartal zu Quartal stark springt (Apple:
elfmal um mehr als 25 %). Seit Modellversion 2.0.0 sind die Verfeinerungen umgesetzt, die diese Sprünge
betreffen, seit 2.2.0 auch die Begrenzung der Überrendite. Die größenabhängige ICR-Tabelle ist für ein
S&P-500-Modell nicht nötig, eine Länderrisikoprämie ist mit den vorhandenen Daten nicht umsetzbar:

| Geplante Verfeinerung (WI 9.5.6) | Stand | Umsetzung bzw. Begründung |
|---|---|---|
| Konvergenz von effektivem und marginalem Steuersatz | umgesetzt | läuft in zehn Schritten auf den gesetzlichen Satz (21 %, vor 2018 35 %); Fremdkapitalkosten mit dem gesetzlichen Satz |
| Glättung von ROC, Reinvestitionsrate und Wachstum über mehrere Jahre | umgesetzt | Summen über fünf Jahre ([3.5](#35-wachstum-konvergenz-und-terminal-value)) |
| Normalisierung der Aktienrückkäufe im FCFE-Pfad | umgesetzt | über die Normalisierung: die Reinvestitionsquote im FCFE-Pfad ist Jahresüberschuss minus Dividenden und Rückkäufe, summiert über fünf Jahre |
| ROC-Deckelung auf Basis des WACC der stabilen Phase | umgesetzt (2.2.0) | stabile Kapitalrendite höchstens WACC der stabilen Phase + 5 %-Punkte, wie im FCFE-Pfad ([3.5](#35-wachstum-konvergenz-und-terminal-value)) |
| Länderspezifische Marktrisikoprämie und risikofreier Zins | Zins: nicht nötig; Länderrisiko: nicht umgesetzt (Daten) | Der risikofreie Zins richtet sich nach der Währung der Cashflows (Damodaran); alle Berichte sind in US-Dollar, der US-Zins ist also richtig. Die Länderrisikoprämie richtet sich dagegen danach, wo ein Unternehmen tätig ist, nicht nach Sitz oder Berichtswährung (Little Book S. 247). Dafür wären Umsätze je Region nötig, die nicht im Datenbestand liegen; das Profil nennt nur den Firmensitz (der auch außerhalb der USA liegen kann, z. B. Accenture und Medtronic in Irland, Chubb in der Schweiz). Alle Unternehmen erhalten deshalb die Marktrisikoprämie der USA |
| Größenabhängige ICR-Tabelle | nicht nötig | S&P-500-Unternehmen sind Large Caps; die Large-Cap-Tabelle ist sachgerecht (so auch WI 9.5.4) |

Darüber hinaus wurden folgende Punkte geändert, die das WI-Projekt nicht als Verfeinerung vorsieht (ausführliche
Begründungen und Messwerte: [docs/methodik.md](docs/methodik.md), Abschnitte 8.4 und 10):

| Änderung | Modell 2.x (Version) | Warum |
|---|---|---|
| Forschung und Entwicklung | als Investition, Nutzungsdauer je Branche 2–10 Jahre nach Damodaran (2.1.0) | sonst werden Gewinn, Wachstum und Rendite falsch gemessen |
| Beta | Bottom-up: Median der um die Verschuldung bereinigten Branchenbetas, mit eigener Verschuldung (2.3.0) | Damodarans Vorgehen; das Beta einer einzelnen Aktie ist verrauscht |
| Kapital in der Bilanz ≤ 0 | Rendite aus eigener Marge × Umsatz ÷ Kapital der Branche (2.4.0) | statt Abbruch nach Aktienrückkäufen |
| Zyklische Unternehmen | erkannt über das Umsatz-Beta; Marge in 3 Jahren auf den Median über 10 Jahre (2.5) | Boom oder Krise nicht fortschreiben |
| Vorübergehender Verlust | wie zyklisch normalisiert, im Verlustjahr keine Steuer (2.5) | statt Abbruch (Intel 2024) |
| Rendite der stabilen Phase | zusätzlich mindestens die Kapitalkosten (2.5) | auf Dauer verdient ein Unternehmen mindestens seine Kapitalkosten |
| Eigenkapitalwert ≤ 0 | Abbruch „Schulden übersteigen den Unternehmenswert“ (2.5) | begrenzte Haftung; für die Optionsbewertung fehlt die Laufzeit der Schulden |
| Leasing | Zinsanteil der Leasingraten zurück ins EBIT (2.5.5) | die Schulden enthalten das Leasing bereits |
| Minderheitsanteile, Vorzugsaktien | vom Eigenkapitalwert abgezogen (2.5.5) | gehören nicht den Stammaktionären |
| Wachstumsdeckel | greift der 15-%-Deckel, sinkt die Reinvestitionsquote auf Wachstum ÷ Rendite (2.6.0) | Wachstum, Reinvestition und Rendite müssen zusammenpassen |
| Zahlungsnetzwerke, Börsen, Makler | FCFF-Pfad, eigene Vergleichsgruppe, feste Liste (17 Unternehmen; 2.6.0) | Damodaran (Kap. 9); weicht von WI Abb. 4.1 ab, mit dem Betreuer abzustimmen |
| REITs, regulierte Versorger | Eigenkapitalpfad nach der Branche (Dividendenmodell; 2.7.0) | schwache Werte der REITs wegen gedrückten Jahresüberschusses, FFO nicht verwendet |
| Wachstumsunternehmen | Umsatzmethode bei nachhaltigem Umsatzwachstum über 20 %, nicht zyklisch (2.7.0) | Damodaran (Kap. 5 und 6); Schwelle und Obergrenzen sind Projektentscheidungen |
| Verlust im Eigenkapitalpfad | Durchschnitt der Vorjahre statt Abbruch (2.7.1) | normalisierter Gewinn |
| Stichtagsregel | Einreichungsdatum des Berichts statt 45 Tage ([3.2](#32-stichtagsprinzip)) | exakt statt pauschal |
| Rückblick | Kursänderung abzüglich S&P 500 | in guten Börsenjahren steigt fast jede Aktie; aussagekräftig ist nur der Vergleich mit dem Markt |

**Zyklische Unternehmen (2.5) im Einzelnen.** Ob ein Unternehmen zyklisch ist, wird berechnet, nicht aus einer
Liste gelesen: Für jedes der letzten zehn Jahre ist die Konjunktur das mittlere Umsatzwachstum (Median) aller
S&P-500-Mitglieder am Stichtag, nur aus Quartalen, die damals bekannt waren. Das **Umsatz-Beta** ist die
Steigung der Regression des eigenen Umsatzwachstums auf dieses Konjunkturwachstum. Zyklisch ist, wessen
Umsatz-Beta mindestens 2,5 und Korrelation mindestens 0,5 beträgt – der Umsatz schwankt mindestens 2,5-mal so
stark wie die Wirtschaft und folgt ihr erkennbar (Öl und Gas 5–10, Stahl 5, Airlines 5; Apple rund 1, Amazon nahe 0).
Zwei einfachere Regeln wurden geprüft und verworfen: Eine starke Schwankung der Marge erfasste auch
Wachstumsunternehmen mit steigender Marge (Amazon, Salesforce, Netflix), eine feste Branchenliste stufte Tesla
wie Ford ein. Für zyklische Unternehmen läuft die operative Marge in drei Jahren auf den **Median** der letzten
zehn Jahre; auch Kapitalrendite und Reinvestitionsquote sind Mediane der einzelnen Jahre statt Summen über fünf
Jahre. Der Median ist nötig, weil Krisen- und Abschreibungsjahre die Summen fast auf null drücken: Bei United
Airlines ergaben die Summen 2019–2024 eine Rendite von 1 % und eine Reinvestitionsquote von 629 %.

**Annahmen der Verfeinerungen.** Nutzungsdauer der Forschung je Branche nach Damodaran (o. J. d); seine
Branchennamen stammen aus Value Line, die Zuordnung der 141 FMP-Branchen ist eine eigene Entscheidung
(vollständig in [docs/methodik.md](docs/methodik.md), Abschnitt 12), ohne Branche im Profil gelten fünf Jahre.
Normalisierung über fünf Jahre (Damodaran: fünf bis zehn); Körperschaftsteuersatz des Bundes ohne Steuern der
Bundesstaaten; Vergleichsgruppe des Betas nach FMP-Branche bzw. Sektor, mindestens fünf Unternehmen.

**Der WI-Rechenweg bleibt erhalten.** Die neuen Angaben sind optionale Eingaben der Rechenfunktionen. Fehlen
sie, rechnet das Modell exakt wie im WI-Projekt. Der Abgleich mit den WI-Tabellen ([5.1](#51-validierung-gegen-das-wi-projekt))
läuft deshalb unverändert und belegt weiterhin, dass die Grundformeln stimmen. Die Wirkung der Änderungen ist
in [5.2](#52-fallbeispiel-apple-zum-16102024) gemessen.

**Übernahmen als Reinvestition (getestet, nicht übernommen).** Damodaran zählt Übernahmen zur Reinvestition und mittelt sie
über viele Jahre. Eine Testrechnung (Mittel der Übernahmeausgaben aus `acquisitionsNet` der letzten zehn Jahre als zusätzliche
Reinvestition, 16.10.2024, 500 Unternehmen) ändert 310 Werte um mehr als 1 %, 198 um mehr als 10 % und 127 um mehr als 25 %;
Amgen steigt von 58 \$ auf 149 \$, Sba Communications um das 25-Fache, vier Unternehmen werden nicht mehr bewertbar. Der Grund:
Die höhere Reinvestitionsquote erhöht über Reinvestition × Rendite auch das Startwachstum, und der Effekt überwiegt den
niedrigeren Cashflow. Weil das Ergebnis stark streut und kein Maß dafür vorliegt, welche Werte besser sind, ist die Regel
nicht im Modell.

### 3.9 Nicht bewertbare Unternehmen

Das Modell bricht bewusst ab, wenn die Rechnung keinen sinnvollen Wert liefern würde; eine Zahl, die sich nicht
begründen lässt, wäre schlechter als keine (WI Kap. 6.2.3). Den Grund zeigt die Bewertungsübersicht je
Unternehmen im Reiter „Nicht bewertbar“, der Investment-Check als Meldung. Am 16.10.2024 betraf das 30 von 500
Mitgliedern (6,0 %), im systematischen Rückblick 466 von 5.001 Bewertungsversuchen (9,3 %,
[5.5](#55-systematischer-rückblick)). Die Tabelle nennt alle 30 Unternehmen vom 16.10.2024 mit dem Grund; für andere Stichtage
zeigt der Reiter „Nicht bewertbar“ der Bewertungsübersicht die Liste samt Meldung.

| Grund (Meldung) | Was dahintersteckt | 16.10.2024 | Unternehmen (vollständig) |
|---|---|---:|---|
| Schulden übersteigen den Unternehmenswert: fairer Wert ≤ 0 | Barwert aller Cashflows plus Kasse reicht nicht für die Schulden. Eine Aktie kann wegen der begrenzten Haftung nicht weniger als 0 wert sein (2.5). Meist Unternehmen, die dauerhaft mehr investieren, als sie verdienen, und das über Schulden finanzieren. Seit 2.5.5 zählen auch Minderheitsanteile und Vorzugsaktien zu den Ansprüchen vor den Aktionären | 20 | Boeing, Baxter, Catalent, Dayforce, Ford (Kredite der eigenen Autobank), Hasbro, Hess, CarMax, Marathon Oil, Norwegian Cruise Line, Royal Caribbean, RTX, Seagate, Targa Resources, Tyson Foods, Viatris, Walgreens, Warner Bros. Discovery, Western Digital, Williams |
| Ergebnis vor Steuern ≤ 0: Steuersatz nicht bestimmbar | Verlust vor Steuern, der sich nicht normalisieren lässt: Die operative Marge ist positiv und der Verlust entsteht erst unterhalb des EBIT (Zinsen, Abschreibungen auf Beteiligungen), oder die Marge ist auch im Median der letzten zehn Jahre nicht positiv | 6 | Bristol-Myers Squibb, Caesars, 3M, Moderna, Newmont, Stanley Black & Decker |
| Jahresüberschuss ≤ 0: FCFE-Projektion nicht sinnvoll | Banken, Versicherer und Vermögensverwalter (FCFE-Pfad) mit Verlust | – | seit 2.7.1 ersetzt der Durchschnitt der letzten Jahre ein Verlustjahr (AIG, Invesco, Truist, Eversource, Ventas wurden dadurch bewertbar); bleibt nur, wenn auch der Durchschnitt nicht positiv ist |
| zu wenige Quartale bis zum Stichtag | für TTM und Vorjahr nötig: 8 Quartale GuV, 5 Bilanz; betrifft Abspaltungen und Neuemissionen | 2 | Amentum, GE Vernova |
| Investiertes Kapital ≤ 0 und keine Branche mit mindestens 5 Vergleichsunternehmen | Bilanzkapital nach Aktienrückkäufen negativ, Umsatz ÷ Kapital der Branche nicht bestimmbar (2.4) | 1 | Cardinal Health |
| Eigenkapital des Vorjahres ≤ 0: ROE nicht bestimmbar | Finanzpfad mit negativem Eigenkapital nach Aktienrückkäufen | 1 | SBA Communications (REIT, negatives Eigenkapital nach Rückkäufen); MSCI zählt seit 2.6.0 nicht mehr als Bank (FCFF) |
| EBIT nach Steuern ≤ 0 und keine normalisierbaren Vorjahre | operativer Verlust ohne zehn brauchbare Vorjahre | – | – |
| Kein aktueller Kurs / kein Beta / Wert fehlt | Datenlücken: umbenannter Ticker, Aktie nicht mehr gehandelt, fehlendes Feld im Bericht | – | – |
| WACC der stabilen Phase ≤ stabiles Wachstum | Terminal Value nicht definiert; tritt praktisch nicht auf | – | – |

Einzelne Kürzel im Datenstand 09/2026 trugen Daten anderer Firmen (z. B. Paramount) oder hatten nicht angepasste Kurse nach
Abspaltungen (Becton Dickinson, FedEx); sie wurden korrigiert bzw. sind nicht bewertbar (MON, STI, XL u. a.; kleiner
Survivorship-Bias). Die Einzelheiten stehen in [docs/methodik.md](docs/methodik.md), Abschnitt 4 (Datenkorrekturen).

Fachlich sind die ersten beiden Gründe die wichtigsten. Damodaran würde beide Gruppen bewerten: Aktien mit
Schulden über dem Unternehmenswert als Option auf das Unternehmen, Versorger und REITs über ihre Ausschüttungen
(Dividendenmodell, seit 2.7.0 umgesetzt), Verluste mit normalisierten Gewinnen und Verlustvortrag. Umgesetzt sind davon die Teile, die
sich als feste Regel ohne Einzelfallannahmen formulieren lassen (Normalisierung über den Zyklus,
vorübergehender Verlust); die übrigen sind in [6](#6-grenzen-des-modells) und [7](#7-fazit-und-ausblick)
beschrieben.

### 3.10 Herkunft der Erklärungen

Die Tooltips und die aufklappbaren Sätze „Warum hat sich … verändert?“ unter den Grafiken 2 bis 5 werden
**nicht von einer KI erzeugt**, weder beim Programmieren noch zur Laufzeit. Jeder Satz entsteht in
`app/domain/explain.py` nach festen Regeln aus denselben Geschäftsjahreszahlen, die die Grafik zeigt
(`app/pipeline/check.py`, Rohdaten aus den FMP-Dateien, nur Berichte, die am Stichtag eingereicht waren):

1. **Zerlegen:** Die Kennzahl wird in ihre Bausteine zerlegt, deren Veränderungen zusammen genau die Veränderung
   der Kennzahl ergeben (geprüft in `test_explain.py`).
2. **Ordnen:** Der Satz nennt den Baustein mit der größten Wirkung („vor allem durch“) und einen zweiten, wenn er
   mindestens ein Viertel der Veränderung ausmacht („außerdem“ bei gleicher, „wirkte dagegen“ bei entgegengesetzter
   Richtung).
3. **Formulieren:** Die Wörter stammen aus festen Satzbausteinen im Code; nur die Zahlen und die Namen der
   Bausteine wechseln. Dieselben Zahlen ergeben deshalb immer denselben Satz.

Die Zahlen sind abgeschnitten, nicht gerundet. Werden die angezeigten Bausteine addiert, kann die Summe deshalb um
0,1 Mrd. \$ von der angezeigten Veränderung abweichen; gerechnet wird mit den ungekürzten Werten. Die folgenden
Beispiele (Apple, Stichtag 16.10.2024, Beträge in Mrd. \$, aus den Rohdaten nachgerechnet) zeigen für jede
Grafik den Satz und seine Rechnung.

**Grafik 2 · Free Cashflow 2018.** Satz: „2018: 90,1 Mrd. \$ (+133 %) – stieg um 51,5 Mrd. \$, vor allem durch
das Working Capital (+39,7 Mrd. \$; 34,6 Mrd. \$ freigesetzt, Vorjahr 5,0 Mrd. \$ gebunden).“

| Baustein | 2017 | 2018 | Wirkung auf den FCFF |
|---|---:|---:|---:|
| EBIT | 61,344 | 70,898 | +9,554 |
| Steuern auf das EBIT | 15,064 | 13,004 | +2,060 (weniger Steuern) |
| Investitionen | 12,795 | 13,313 | −0,518 |
| Abschreibungen | 10,157 | 10,903 | +0,746 |
| Zunahme Working Capital | +5,016 | −34,694 | +39,710 |
| **FCFF** | **38,626** | **90,178** | **+51,552** |

FCFF = EBIT − Steuern − Investitionen + Abschreibungen − Zunahme Working Capital. Die fünf Wirkungen ergeben
zusammen genau +51,552; die größte ist das Working Capital, der zweitgrößte Baustein (EBIT) liegt unter
einem Viertel der Veränderung (+9,554 von +51,552) und wird deshalb nicht genannt.

**Grafik 3 · Kapitalrendite 2020.** Satz: „2020: 33,4 % (Vorjahr 26,1 %) … – vor allem durch das kleinere Kapital
(−17 %), unter anderem nach Aktienrückkäufen von 66,1 Mrd. \$.“ Kapitalrendite = Gewinn (EBIT nach Steuern
inkl. Forschung) ÷ Kapital zu Jahresbeginn: 59,960 ÷ 229,680 = 26,1 % (2019) und 63,447 ÷ 189,877 = 33,4 %
(2020). Der Gewinn stieg um 5,8 %, das Kapital sank um 17,3 %. Verglichen werden die Wirkungen auf die Rendite
als logarithmische Änderungen: Gewinn ln(63,447 ÷ 59,960) = +0,057, Kapital −ln(189,877 ÷ 229,680) = +0,190.
Das Kapital wirkte gut dreimal so stark; „etwa gleich stark“ hieße, dass die kleinere Wirkung mindestens 75 % der
größeren erreicht. Weil das Eigenkapital sank, nennt der Satz die Aktienrückkäufe des Vorjahres (66,116).

**Grafik 4 · Kasse minus Schulden 2019.** Satz: „2019: Kasse − Schulden 97,8 Mrd. \$ – sank um 24,7 Mrd. \$:
Free Cashflow +52,3 Mrd. \$, Ausschüttung −80,2 Mrd. \$, Übriges +3,1 Mrd. \$ (Kasse −31,2 Mrd. \$, Schulden
−6,4 Mrd. \$).“ Kasse und Wertpapiere 237,100 → 205,898, Schulden 114,483 → 108,047; Nettokasse 122,617 →
97,851, also −24,766. Davon Free Cashflow +52,301 und Ausschüttung −80,235; „Übriges“ ist der Rest
(−24,766 − 52,301 + 80,235 = +3,168), also alles, was die Daten nicht weiter aufschlüsseln.

**Grafik 5 · Ausschüttung 2019.** Satz: „2019: 80,2 Mrd. \$ ausgeschüttet (… Dividenden 14,1 Mrd. \$, Rückkäufe
66,1 Mrd. \$) – 27,9 Mrd. \$ mehr als der Free Cashflow, bezahlt vor allem aus der Kasse (−31,2 Mrd. \$).“
Ausschüttung = Dividenden 14,119 + Rückkäufe 66,116 = 80,235; Lücke = 80,235 − 52,301 = 27,934. Die Kasse sank
um 31,202, die Schulden ebenfalls (−6,436); weil die Kasse stärker sank, als neue Schulden hinzukamen, lautet der
Satz „aus der Kasse“.

Der KI-Assistent hat beim Programmieren dieser Regeln geholfen ([9](#9-hinweis-zur-nutzung-von-ki)); die Regeln,
die Satzbausteine und die Schwellen (ein Viertel, 75 %) sind im Code festgelegt und hier offengelegt.

---

## 4 Entwurf und Implementierung

### 4.1 Architektur

Die Anwendung ist in Schichten gegliedert. Abhängigkeiten zeigen nur nach innen: Die Rechenlogik (`domain`)
kennt weder Datenbank noch Oberfläche und kann deshalb ohne beide getestet werden.

```mermaid
flowchart TB
    subgraph Oberfläche
        V["views<br/>Streamlit-Seiten, Diagramme"]
    end
    subgraph Ablaufsteuerung
        P["pipeline<br/>Daten zum Stichtag sammeln,<br/>bewerten, speichern, Verlauf, Branche,<br/>Kennzahlen je Geschäftsjahr"]
        I["importer<br/>Dateien → MongoDB"]
    end
    subgraph Datenzugriff
        R["db<br/>Verbindung, Collection-Namen,<br/>Abfragen"]
    end
    subgraph Rechenlogik
        D["domain<br/>Bewertung, Beta, Geschäftsjahre,<br/>Indexmitgliedschaft, Ampeln"]
    end
    V --> P
    V --> D
    V -.-> R
    P --> R
    P --> D
    I --> R
    R --> M[("MongoDB")]
```

*Abb. 1: Schichten und Abhängigkeiten. Gestrichelt: einfache Leseabfrage der Unternehmensliste (`views/state.py`). Quelle: eigene Darstellung.*

| Schicht | Aufgabe | darf nicht |
|---|---|---|
| `domain` | reine Funktionen: Eingaben rein, Ergebnis raus | auf Datenbank oder Streamlit zugreifen |
| `db` | Abfragen formulieren, Dokumente zurückgeben | rechnen |
| `pipeline` | Stichtagsregeln anwenden, Eingaben zusammenstellen, `domain` aufrufen, speichern | Formeln enthalten |
| `importer` | Dateien lesen, Dokumente schreiben (wiederholbar) | bewerten |
| `views` | darstellen, Benutzereingaben entgegennehmen | Formeln enthalten |

Eine vollständige Clean Architecture mit abstrakten Repository-Schnittstellen und Dependency Injection
(vgl. Martin 2018) wurde bewusst nicht umgesetzt: Die Datenbank wird in der Anwendung nicht ausgetauscht, und
die eigentliche Fachlogik ist bereits ohne Datenbank testbar. Das hält den Code für einen Prototyp schlank.

### 4.2 Verzeichnisstruktur

```text
dcf/
├── compose.yaml, Dockerfile, requirements.txt   Dienste mongo und app, Image, Pakete mit festen Versionen
├── .env.example              Vorlage für Zugangsdaten (.env wird nicht eingecheckt)
├── mongo/init/               legt beim ersten Start den App-Benutzer an
├── data/                     Rohdaten (nicht im Repository, Aufbau siehe Abschnitt 8)
├── docs/                     methodik.md (Annahmen, Parameter, Abweichungen), img/ (Screenshots)
└── app/
    ├── main.py, config.py    Einstieg und Seitennavigation, Einstellungen aus Umgebungsvariablen
    ├── domain/               reine Fachlogik ohne Datenbank
    │   ├── valuation.py      FCFF- und FCFE-Bewertung, Rating, Indikation, Normalisierung, F&E, Steuersatz
    │   ├── cycle.py          zyklische Unternehmen: Umsatz-Beta, Marge über den Zyklus (2.5)
    │   ├── rd_life.py        Nutzungsdauer der F&E je Branche (Damodaran, R&DConv.xls)
    │   ├── beta.py           Beta-Regression, Bottom-up-Beta (bereinigen, zurückrechnen, Median)
    │   ├── scorecard.py, explain.py   Investment-Check: Ampelgrenzen, Gesamturteil, Tooltips
    │   ├── evaluation.py     Statistik des Rückblicks (Quintile, Rangkorrelation)
    │   ├── fiscal_year.py, index_membership.py   Geschäftsjahre aus Quartalen, S&P-500-Mitglieder an einem Tag
    │   └── check_valuation.py, check_fiscal_year.py   Abgleich mit den WI-Tabellen, Prüfung der Jahresbildung
    ├── db/                   Verbindung, Collection-Namen, Abfragen
    ├── importer/             liest die Rohdateien: Berichte, Stammdaten, Kurse, Zins/ERP/ICR, Indexänderungen
    ├── pipeline/
    │   ├── inputs.py         Eingaben zum Stichtag inkl. Quellenangaben, Jahresblöcke für die Normalisierung
    │   ├── run.py, history.py, check.py   Bewertung ausführen und speichern, Verlauf und Branche, Kennzahlen je Jahr
    │   ├── backtest.py       systematischer Rückblick über alle S&P-500-Unternehmen
    │   └── screener.py       Bewertungsübersicht aller Mitglieder an einem Stichtag
    ├── views/                Seiten Investment-Check, Rechenweg, Branche, Bewertungsübersicht; charts.py, state.py
    └── tests/                automatische Tests (siehe 4.7)
```

### 4.3 Datenfluss

```mermaid
flowchart LR
    subgraph Dateien
        F1["FMP-JSON<br/>Berichte, Kurse, Profile"]
        F2["Excel<br/>DGS10, ERP, ICR"]
        F3["^GSPC.json"]
        F4["Indexänderungen"]
    end
    subgraph "MongoDB (Stammdaten)"
        S1[(statements)]
        S2[(prices)]
        S3[(companies)]
        S4[(market_data)]
        S5[(index_changes)]
    end
    subgraph "MongoDB (Bewertungen)"
        B1[(raw_data)]
        B2[(computed_inputs)]
        B3[(dcf_results)]
    end
    F1 -- Import --> S1 & S2 & S3
    F2 -- Import --> S4
    F3 -- Import --> S2
    F4 -- Import --> S5
    S1 & S2 & S3 & S4 & S5 -- "Abfrage zum Stichtag" --> P["pipeline"]
    P -- "Phase 1" --> B1
    P -- "Phase 2" --> B2
    P -- "Phase 3" --> B3
    B3 --> UI["Dashboard"]
    P --> UI
```

*Abb. 2: Datenfluss vom Import bis zur Anzeige. Quelle: eigene Darstellung.*

**Import.** Die Rohdateien werden einmalig in MongoDB übernommen. Quartalsberichte werden dabei vereinheitlicht
(Ticker, Berichtsart, Quartalsende als Datum, Geschäftsjahr, Werte). Der Import ist wiederholbar: Bestehende
Dokumente werden ersetzt (Upsert), nicht verdoppelt.

**Bewertung.** Für einen Stichtag fragt `pipeline/inputs.py` gezielt die benötigten Dokumente ab, jeweils mit den
Stichtagsregeln aus [3.2](#32-stichtagsprinzip). Zu jeder Eingabe wird ihre Herkunft festgehalten (z. B.
„Schlusskurs vom 16.10.2024“, „Damodaran 2023“, „Quartal bis 29.06.2024, eingereicht 02.08.2024“, „Summen über
5 Jahre (09/2019–06/2024)“, „Regression 60 Monatsrenditen gegen S&P 500 (Standardfehler 0,14, R² …)“). Diese Quellenangaben erscheinen auf der Seite Rechenweg.

**Speicherung in drei Phasen** (Kap. 6.2 des WI-Projekts): Rohdaten mit Quellen, berechnete Kennzahlen und
Ergebnis werden getrennt gespeichert und über eine gemeinsame `run_id` verknüpft.

### 4.4 Datenmodell

| Collection | Inhalt | Schlüssel | Schreibweise |
|---|---|---|---|
| `statements` | ein Dokument je Unternehmen, Berichtsart und Quartal | `ticker`, `statement_type`, `fiscal_year`, `period` | Upsert beim Import |
| `prices` | ein Dokument je Ticker und Handelstag (inkl. ^GSPC) | `ticker`, `date` | Upsert beim Import |
| `companies` | Stammdaten aus dem Profil | `ticker` | Upsert beim Import |
| `market_data` | Zinsreihe (täglich), ERP und ICR-Tabelle (jährlich) | `series`, `date` bzw. `year` | Upsert beim Import |
| `index_changes` | Aufnahmen und Entfernungen im S&P 500 | `date` | Upsert beim Import |
| `raw_data` | Phase 1: alle Eingaben einer Bewertung mit Quellen | `run_id` | nur anfügen |
| `computed_inputs` | Phase 2: Zwischenergebnisse und Unternehmenstyp | `run_id` | nur anfügen |
| `dcf_results` | Phase 3: Projektion, Terminal Value, fairer Wert, Indikation | `run_id` | nur anfügen |

```mermaid
erDiagram
    companies ||--o{ statements : "ticker"
    companies ||--o{ prices : "ticker"
    raw_data ||--|| computed_inputs : "run_id"
    raw_data ||--|| dcf_results : "run_id"
    companies ||--o{ dcf_results : "ticker"

    dcf_results {
        string run_id
        string ticker
        date valuation_date
        date created_at
        string model_version
        string series
        string path
        string company_type
        float intrinsic_value
        float market_price
        float difference_percent
        string investment_signal
        array projection
        object terminal
        object bridge
        array notes
    }
    statements {
        string ticker
        string statement_type
        date period_end
        int fiscal_year
        object data
    }
```

*Abb. 3: Datenmodell (Auszug). Quelle: eigene Darstellung.*

**Append-only.** Bewertungen werden nie überschrieben. Jede trägt Zeitstempel und Modellversion
(`MODEL_VERSION`). Ändert sich eine Formel, wird die Version erhöht; alte Ergebnisse bleiben mit ihren
damaligen Eingaben erhalten und nachvollziehbar. Bewertungen des Verlaufs (Investment-Check, Abschnitt 1)
tragen zusätzlich `series = "verlauf"`, damit sie sich von Einzelbewertungen unterscheiden lassen.

### 4.5 Module im Einzelnen

**`domain/valuation.py`** enthält beide Bewertungspfade als reine Funktionen (`value_fcff`, `value_fcfe`), jeder
Rechenschritt mit der Formelnummer des WI-Projekts kommentiert. Die FCFF-Formel steht an genau einer Stelle
(`free_cash_flow_to_firm`) und wird von Bewertung, Verlauf und Branchenvergleich gemeinsam genutzt, ebenso die
Ausschüttung im FCFE-Pfad (`shareholder_payout`). Die Verfeinerungen bestehen aus kleinen Bausteinen
(`normalized_base`, `cycle_base`, `research_asset`, `marginal_tax_rate`) und Schaltern in den Eingaben. Unplausible
Eingaben (negatives Ergebnis vor Steuern, negatives Kapital, Kapitalkosten ≤ Dauerwachstum, Eigenkapitalwert ≤ 0)
führen zu einem `ValuationError` mit verständlicher Meldung, nicht zu einer falschen Zahl.

**`domain/cycle.py`** (2.5) erkennt zyklische Unternehmen (`revenue_sensitivity`, `assess_cycle`), bildet den Weg der
Marge zum Median (`margin_path`) und erkennt vorübergehende Verluste (`temporary_loss`); die Konjunkturreihe bildet
`pipeline/inputs.py` aus allen S&P-500-Mitgliedern am Stichtag.

**`domain/scorecard.py`** und **`domain/explain.py`** enthalten die sechs Kriterien, das Gesamturteil und die Tooltips des
Investment-Checks als reine Funktionen; alle Grenzen stehen als Konstanten am Dateianfang ([3.7](#37-investment-check),
[3.10](#310-herkunft-der-erklärungen)).

**`domain/beta.py`** bildet Monatsrenditen, Regression und die Bausteine des Bottom-up-Betas (`unlever`, `relever`,
`peer_median`; [3.4](#34-kapitalkosten-und-beta)); die Monatsrenditen jedes Unternehmens werden nur einmal geladen,
und nur Monate vor dem Stichtag gehen in die Regression ein. **`domain/fiscal_year.py`** fasst Quartale zu
Geschäftsjahren zusammen (Stromgrößen summiert, Bestandsgrößen zum letzten Quartal),
**`domain/index_membership.py`** rekonstruiert die S&P-500-Mitglieder eines Tages aus dem Änderungsprotokoll.

**`pipeline/inputs.py`** ist die einzige Stelle mit Stichtagslogik (`known_at`: Einreichungsdatum bzw. Ersatzregel).
Hier werden die FMP-Vorzeichen umgedreht, die bekannten Quartale in Jahresblöcke zerlegt und die Branchenmediane
je Gruppe und Stichtag nur einmal berechnet. **`pipeline/history.py`** bewertet für jedes Quartal der letzten zehn Jahre
nur die noch fehlenden Stichtage, **`pipeline/check.py`** stellt die Kennzahlen je Geschäftsjahr mit derselben
Stichtagsregel und denselben Formeln wie die Bewertung zusammen (Verlustjahre mit Steuersatz 0).

**`pipeline/backtest.py`** bewertet für den Rückblick ([5.5](#55-systematischer-rückblick)) alle Mitglieder an je einem
Stichtag pro Jahr und setzt nach einem Abbruch fort; **`pipeline/screener.py`** bewertet für die Bewertungsübersicht
alle Mitglieder an einem Stichtag. **`views/`** enthält je Seite eine Datei, alle Diagramme liegen in `charts.py`;
aufwendige Abfragen werden mit `st.cache_data` zwischengespeichert.

### 4.6 Containerisierung und Sicherheit

`compose.yaml` definiert zwei Dienste:

- **`mongo`**: offizielles Image `mongo:7.0`, Daten in einem Docker-Volume, Healthcheck per `mongosh`. Ein
  Skript in `mongo/init/` legt beim ersten Start einen eigenen App-Benutzer an, der nur auf die Datenbank
  `dcf_valuation_db` lesen und schreiben darf. Das Administratorkonto wird von der Anwendung nicht verwendet.
- **`app`**: eigenes Image auf Basis von `python:3.14-slim`. Startet erst, wenn die Datenbank als „healthy“
  gemeldet ist. Läuft als nicht privilegierter Benutzer, mit eigenem Healthcheck über den Streamlit-Endpunkt.

Weitere Maßnahmen:

- Zugangsdaten stehen ausschließlich in der `.env`-Datei. Sie ist per `.gitignore` vom Repository und per
  `.dockerignore` vom Image ausgeschlossen; eingecheckt wird nur die Vorlage `.env.example` ohne Werte.
- Beide Ports sind nur an `127.0.0.1` gebunden, also von anderen Rechnern im Netz nicht erreichbar.
- Die Rohdaten werden schreibgeschützt in den Container eingebunden und nicht ins Image kopiert.
- Das Image installiert zuerst nur `requirements.txt`; bei Codeänderungen wird diese Schicht aus dem Cache
  wiederverwendet, was den Neubau beschleunigt.

### 4.7 Tests

Die Tests konzentrieren sich auf die Rechenlogik, weil dort ein Fehler unbemerkt zu falschen Werten führt.

**Abgleich mit dem WI-Projekt** (`python -m app.domain.check_valuation`): Mit den Eingaben aus den Tabellen des
WI-Projekts wird jeder Zwischenwert (Steuersatz, Kapitalrendite, WACC, Terminal Value, Wert je Aktie) mit
dem dort dokumentierten Wert verglichen.

**Automatische Tests** (`pytest`, 98 Tests: 18 in `test_model.py`, 5 in `test_scorecard.py`, 48 in
`test_damodaran.py`, 4 in `test_evaluation.py`, 6 in `test_charts.py`, 7 in `test_explain.py`, 10 in `test_integration.py`, alle unter
`app/tests/`):

| Bereich | Geprüft wird |
|---|---|
| WI-Abgleich und Formeln | Apple 92,71 \$ (Tab. 7.5), JPMorgan 323,08 \$ (Tab. 8.5); die FCFF-Hilfsfunktion liefert denselben Wert wie die Bewertung |
| Grenzfälle und Abbrüche | Steuersatz > 100 % und < 0 % wird begrenzt; Ergebnis vor Steuern ≤ 0, Eigenkapitalwert ≤ 0 und fehlende Vorjahre brechen ab; Startwachstum von 50 % wird auf 15 % begrenzt |
| Stichtagsregeln | das Apple-Quartal bis 28.09.2024 (eingereicht 01.11.2024) gilt am 16.10.2024 als unbekannt; Geschäftsjahre (Umsatz summiert, Aktienzahl nicht, fehlendes Quartal abgelehnt); Indexmitglieder vor, zwischen und nach Aufnahme und Entfernung |
| Verfeinerungen (2.0 bis 2.5.5) | Normalisierung, Forschung und Entwicklung (Damodarans Rechenbeispiel), Nutzungsdauer je Branche, Begrenzung der Überrendite, Steuersatz (35 % bis 2017, 21 % ab 2018), Leasing und Minderheitsanteile |
| Beta und Kapitalkosten | Regression (bekanntes Beta 1,5 exakt wiedergefunden), Bereinigen und Zurückrechnen um die Verschuldung, Median erst ab fünf Werten, keine Renditen nach dem Stichtag |
| Zyklische Unternehmen, Verlust, Kapital ≤ 0 | Umsatz-Beta und Schwellen (2,5 und 0,5), Median über zehn Jahre, vorübergehender Verlust, Kapitalrendite aus Branchenwert (2.4.0) |
| Modell 2.6 und 2.7 | Wachstumsdeckel mit Reinvestition, Nicht-Banken im FCFF-Pfad, Eigenkapitalpfad für Versorger und REITs, Umsatzmethode (ein/aus, Pfad, Deckel, Verlust), Verlustjahr im FCFE-Pfad |
| Rückblick und Investment-Check | Rangplätze, Rangkorrelation, Quintile, Mehrrendite gegen den Markt; CAGR, Ampelgrenzen aller sechs Kriterien, Gesamturteil trennt Preis und Qualität |
| Diagramme und Erklärungen | Prozentangaben (ab +200 % gekappt, Verlustjahre), abgeschnittene Beträge, Tooltip-Sätze und Jahresübersicht |
| Integration (Datenbank im Arbeitsspeicher) | Bewertung von der Abfrage bis zur Speicherung in drei Phasen; ein am 04.11. eingereichtes Quartal ist am 16.10. unbekannt |

Die Tests benötigen keine laufende Datenbank und laufen in wenigen Sekunden. Die Integrationstests bauen
dafür mit `mongomock` eine Datenbank im Arbeitsspeicher mit zwölf künstlichen Unternehmen auf, sodass
derselbe Code wie im Betrieb von der Abfrage bis zur Speicherung durchläuft.

---

## 5 Resultate

### 5.1 Validierung gegen das WI-Projekt

| Unternehmen | Pfad | Wert laut WI-Projekt | Wert der Anwendung (WI-Eingaben) | Abweichung |
|---|---|---|---|---|
| Apple Inc. (16.10.2024) | FCFF | 92,71 \$ (Tab. 7.5) | 92,73 \$ | +0,02 % |
| JPMorgan Chase & Co. | FCFE | 323,08 \$ (Tab. 8.5) | 322,87 \$ | −0,07 % |

Alle Zwischenwerte (Steuersatz, Kapitalrendite, WACC, Terminal Value) stimmen innerhalb der
Rundungsgenauigkeit der WI-Tabellen überein (Prozentwerte ±0,01 %-Punkte, Endwert ±0,1 %). Die
verbleibenden Abweichungen entstehen, weil das WI-Projekt mit gerundeten Zwischenwerten weiterrechnet. Der
Abgleich gilt für den WI-Rechenweg (ohne die Eingaben der Verfeinerungen) und läuft auch in Version 2.7.1
unverändert durch.


### 5.2 Fallbeispiel Apple zum 16.10.2024

**Schritt 1: Wirkung des Stichtagsprinzips.** Rechnet die Anwendung den WI-Rechenweg mit den Daten aus der
Datenbank, ergibt sich ein anderer Wert als im WI-Projekt. Der Unterschied geht vollständig auf das
Stichtagsprinzip zurück:

| Eingabe | WI-Projekt | WI-Rechenweg mit Stichtagsdaten | Grund |
|---|---|---|---|
| Basisjahr | 12/2023–09/2024 | 09/2023–06/2024 | Bericht für das Quartal bis 28.09.2024 erst am 01.11.2024 eingereicht |
| Marktrisikoprämie | 4,33 % (Damodaran 2024) | 4,60 % (Damodaran 2023) | Wert 2024 erst im Januar 2025 veröffentlicht |
| Beta | FMP-Profil (heutiger Wert) | 1,24 (Regression, SE 0,14) | Profilwert enthält Zukunftsinformation |
| **Fairer Wert** | **92,71 \$** | **117,30 \$** | |

**Schritt 2: Wirkung der Verfeinerungen.** Ausgehend von 117,30 \$ verändert jede Änderung aus
[3.8](#38-verfeinerungen-des-modells) den Wert so:

| Rechenweg | Startwachstum | Reinvestitionsquote | Kapitalrendite | Fairer Wert |
|---|---|---|---|---|
| WI-Rechenweg (einzelnes Basisjahr) | 4,63 % | 6,4 % | 72,1 % | 117,30 \$ |
| nur gesetzlicher Steuersatz | 4,63 % | 6,4 % | 72,1 % | 111,76 \$ |
| nur Normalisierung (ohne F&E) | −0,25 % | −0,4 % | 58,1 % | 76,39 \$ |
| nur F&E (ohne Normalisierung) | 7,27 % | 14,0 % | 51,8 % | 138,19 \$ |
| Normalisierung + F&E | 3,98 % | 8,5 % | 47,0 % | 123,23 \$ |
| Normalisierung + F&E + Steuersatz | 3,98 % | 8,5 % | 47,0 % | 117,91 \$ |
| + Überrendite am WACC der stabilen Phase begrenzt | 3,98 % | 8,5 % | 47,0 % | 114,63 \$ |
| **+ Bottom-up-Beta (aktuelles Modell)** | **3,98 %** | **8,5 %** | **47,0 %** | **120,94 \$** |

Die Begrenzung der Überrendite der stabilen Phase (Kapitalrendite höchstens WACC der stabilen Phase plus 5 Prozentpunkte)
senkt den fairen Wert um 2,8 %. Das Bottom-up-Beta ersetzt Apples eigenes Beta (1,24) durch das des Sektors Technology
(1,07 nach Anpassung an die Verschuldung); der WACC sinkt von 9,6 % auf 8,8 %, der Wert steigt um 5,5 %. Es wirkt nicht immer
in dieselbe Richtung: Zum 16.10.2016 lag Apples eigenes Beta unter dem der Branche, der Wert sinkt dort (38,05 \$ → 37,05 \$).
Zyklische Unternehmen, Leasing, Minderheitsanteile, Wachstumsdeckel, Dividendenmodell und Umsatzmethode ändern bei Apple nichts:
Apple ist nicht zyklisch (Umsatz-Beta rund 1), macht keinen Verlust, hat keine Minderheitsanteile und erreicht weder den
Wachstumsdeckel noch die Schwelle der Umsatzmethode. Seine Leasingschulden (12,4 Mrd. \$) stehen nur im Jahresbericht, in den
Quartalsberichten laut FMP weder im Feld für Leasing noch in den Schulden; es wird also nichts doppelt gezählt.

Die Tabelle zeigt, warum Normalisierung und F&E zusammengehören: Apple investiert kaum in Sachanlagen, über fünf
Jahre summiert sich die klassische Netto-Reinvestition auf etwa null. Normalisierung allein ergäbe deshalb kein
Wachstum und nur 76,40 \$. Apples eigentliche Investition ist die Forschung (30,9 Mrd. \$ im Basisjahr, davon
9,0 Mrd. \$ über der Abschreibung früherer Jahre). Erst wenn sie als Investition zählt, ergibt sich ein
plausibles Wachstum von 3,98 %. Zugleich sinkt die Kapitalrendite von 72 % auf 47 %, weil 72,6 Mrd. \$
Forschungsvermögen zum investierten Kapital zählen.

| | Modell 2.7.1 |
|---|---|
| Fairer Wert | 120,94 \$ |
| Kurs am 16.10.2024 | 231,78 \$ |
| Abweichung | −47,8 % |
| Indikation | Nicht kaufen – deutlich überbewertet |

Dass der Endwert nahe am WI-Rechenweg liegt (120,94 \$ gegenüber 117,30 \$), ist für diesen Stichtag
Zufall: Die Effekte heben sich hier weitgehend auf. Der Unterschied zeigt sich im **Verlauf**. Verglichen werden
die Quartalsbewertungen von Anfang 2016 bis Ende 2024 (je 36 Stichtage, Modell 2.7.1; für Apple und JPMorgan ändern 2.7.0 und 2.7.1 nichts):

| | Apple | JPMorgan |
|---|---|---|
| Typische Änderung des fairen Werts je Quartal (Median) | 7,0 % | 5,9 % |
| Größte Änderung | 38 % | 38 % |
| Änderungen über 25 % | 2 | 4 |

Die großen Änderungen haben nachvollziehbare Ursachen in den Eingaben: bei Apple das Quartal bis 06/2019
(Startwachstum −0,35 % → +1,52 %, risikoloser Zins 2,02 % → 1,69 %; fairer Wert 45 \$ → 59 \$) und der Jahreswechsel
2023/24 (Marktrisikoprämie 5,94 % → 4,60 %, risikoloser Zins 4,57 % → 4,03 %; 86 \$ → 119 \$), bei JPMorgan vor allem
der Gewinnanstieg 2021 (Jahresüberschuss der letzten vier Quartale 29 → 41 → 48 Mrd. \$; 169 \$ → 232 \$ → 291 \$) und
ebenfalls der Jahreswechsel 2023/24 (201 \$ → 266 \$).

Für JPMorgan zum 16.10.2024 ergibt sich 305,87 \$ (WI-Rechenweg mit Stichtagsdaten: 317,84 \$; mit Normalisierung
302,34 \$) bei einem Kurs von 223,64 \$, also +36,8 % (Kaufen). Mit dem Bottom-up-Beta der Banken sinken die
Eigenkapitalkosten von 9,1 % auf 8,9 %.

Das wichtigste fachliche Ergebnis der Umsetzung bleibt: Ein DCF-Ergebnis hängt stark von scheinbar kleinen
Fragen der Datenabgrenzung und der Messung von Reinvestition ab.

### 5.3 Dashboard

Die Oberfläche besteht aus vier Seiten mit klarer Rolle: Eine Seite gibt die Antwort, eine zeigt jede Zahl im
Detail, eine vergleicht mit der Branche, und eine ordnet alle Unternehmen an einem Stichtag ein. Jedes Diagramm wird in einem
Satz darüber eingeordnet (einschließlich der Ampelgrenzen), darunter fasst ein Satz mit den konkreten Zahlen das
Ergebnis zusammen.

**Investment-Check (Startseite): Soll ich investieren?** Unternehmen und Stichtag wählen und **Bewerten**
klicken; Beta und FK-Quote bestimmt das Modell automatisch. Oben stehen das Gesamturteil und sechs Kacheln mit Ampel ([3.7](#37-investment-check)),
darunter je Kriterium ein Diagramm:

1. *Ist die Aktie günstig?* Wertband (fairer Wert, Spanne bei geänderten Annahmen, Kurs, Zonen aus Tab. 6.3)
   und Verlauf des fairen Werts je Quartal gegen den Kurs mit Kauf- und Verkaufszone. Fehlende
   Quartalsbewertungen werden beim Bewerten automatisch nachgerechnet (Fortschrittsbalken).
2. *Wächst das Unternehmen?* Umsatz und Free Cashflow je Geschäftsjahr (Balken), darüber der Betrag
   (abgeschnitten, unter 1 Mrd. \$ in Mio.) und gelb die Veränderung zum Vorjahr in Prozent; Verlustjahre rot.
   Bei zwei Verlustjahren bezieht sich die Prozentzahl auf die Höhe des Verlusts (von −1 auf −3 Mrd. \$: +200 %,
   der Verlust ist gewachsen); beim Wechsel über die Null steht „ins Plus“ oder „ins Minus“
3. *Verdient es gut?* Kapitalrendite gegen WACC (gepunktet); Linie und Fläche grün, solange die Rendite über
   dem WACC liegt (Wert geschaffen), rot, sobald sie darunter fällt (Wert vernichtet). Die Farbe wechselt genau
   am Schnittpunkt der beiden Linien
4. *Ist es finanziell solide?* Kasse und Wertpapiere gegen Schulden je Geschäftsjahr (bei Banken ausgeblendet)
5. *Was kommt bei mir als Aktionär an?* Dividenden und Aktienrückkäufe (gestapelt) gegen den Free Cashflow
6. *Wie steht es im Vergleich zur Konkurrenz?* Platz in der Branche je Kennzahl

![Seite Investment-Check](docs/img/investment-check.png)
*Abb. 4: Seite Investment-Check. Quelle: eigene Anwendung.*

**Rechenweg.** Jede Zahl der aktuellen Bewertung als Tabelle mit Spalten *Größe · Quelle bzw. Formel · Rechnung ·
Ergebnis*, gegliedert nach den Schritten des Modells. Hier lässt sich jede Zahl bis zur Rohdatei zurückverfolgen,
einschließlich der Jahre der Normalisierung (bei zyklischen Unternehmen zehn, mit Umsatz-Beta und Zielmarge),
der Kapitalisierung der Forschung und des Steuersatzes je Projektionsjahr.

![Seite Rechenweg](docs/img/rechenweg.png)
*Abb. 5: Seite Rechenweg. Quelle: eigene Anwendung.*

**Branche.** Alle Unternehmen des Sektors, die am Stichtag im S&P 500 waren, als Punktwolke (EBIT-Marge gegen
FCFF-Marge; bei Finanzwerten Eigenkapitalrendite gegen Ausschüttungsquote) mit Medianlinien. Ein Klick auf einen
Punkt öffnet dessen Investment-Check. Darunter zeigt „Platz in der Branche“ alle Kennzahlen auf einer
gemeinsamen Skala (besser als … % der Branche), ergänzt um die genauen Werte.

![Seite Branche](docs/img/branche.png)
*Abb. 6: Seite Branche. Quelle: eigene Anwendung.*

**Bewertungsübersicht.** Stichtag wählen und **Alle bewerten** klicken. Kacheln zählen die Unternehmen je
Gruppe, Reiter zeigen sie als Tabelle (Kurs, fairer Wert, Abweichung, Pfad), filterbar nach Sektor und Name.
Ein Klick auf eine Zeile öffnet das Unternehmen im Investment-Check. Beim ersten Aufruf eines Stichtags werden
alle Mitglieder bewertet (Fortschrittsbalken), danach ist die Seite sofort da.

![Seite Bewertungsübersicht](docs/img/bewertungsuebersicht.png)
*Abb. 7: Seite Bewertungsübersicht. Quelle: eigene Anwendung.*

**Bewusst entfernt** wurden nach Rücksprache mit dem Betreuer Diagramme, die die Investitionsfrage nicht direkt beantworten
(Abzinsung je Jahr, Sankey der Wertquellen, Sensitivitäts-Heatmap), die Seiten Cashflow Statement, Datenbestand, Verlauf und
Herleitung, die ausklappbaren Lesehilfen (die Ampelgrenzen stehen jetzt in der Unterzeile des Diagramms) und die Eingabe eigener
Annahmen in der Seitenleiste (nur noch über die Kommandozeile). Der Rechenweg des Modells ist im WI-Projekt ausführlich erklärt,
und jede Zahl steht weiterhin auf der Seite Rechenweg.

### 5.4 Performance

Datenbestand nach dem Import: 1.097 Unternehmensprofile, 552.320 Quartalsberichte und 5.426.989 Tageskurse
(MongoDB-Collections `companies`, `statements`, `prices`).

| Vorgang | gemessene Dauer (Modell 2.7.1) |
|---|---|
| Import aller Rohdaten (einmalig) | ca. 7,3 min (437 s) |
| Einzelbewertung (inkl. Branchenmedian und Bottom-up-Beta; Microsoft) | 1,4 s |
| Einzelbewertung, Branche bereits berechnet (Nvidia, gleicher Sektor und Stichtag) | 0,5 s |
| Verlauf: alle Quartale eines Unternehmens (40 Stichtage, beim ersten Bewerten automatisch; Walmart, Procter & Gamble) | ca. 28 s |
| Seite Branche (erster Aufruf, Sektor Healthcare) | 0,5 s |
| Systematischer Rückblick: 5.001 Bewertungsversuche an 10 Stichtagen ([5.5](#55-systematischer-rückblick)) | ca. 3,6 min |
| Bewertungsübersicht: alle Mitglieder an einem Stichtag (erster Aufruf) | ca. 31 s |

Maßnahmen für kurze Antwortzeiten:

- Abfragen holen nur die benötigten Dokumente (z. B. die letzten vier Quartale vor dem Stichtag), nicht ganze
  Collections.
- Der Branchenmedian (rund 80 Unternehmen × 3 Abfragen) und das Bottom-up-Beta werden je Sektor bzw. Branche
  und Stichtag nur einmal berechnet.
- Für das Bottom-up-Beta werden die Monatsrenditen jedes Unternehmens einmal aus der gesamten Kurshistorie
  gebildet und für alle Stichtage wiederverwendet.
- Seitenübergreifende Daten (Unternehmensliste, Branchenkennzahlen) werden mit `st.cache_data`, die
  Datenbankverbindung mit `st.cache_resource` zwischengespeichert.
- Der Verlauf rechnet nur Stichtage nach, für die mit der aktuellen Modellversion noch kein Ergebnis vorliegt.
- Zusammengesetzte Indizes auf `statements (ticker, period_end)` und `prices (ticker, date)` sorgen dafür,
  dass die Stichtagsabfragen ohne vollständigen Durchlauf der Collection auskommen.


### 5.5 Systematischer Rückblick

Ein Rückblick über ein einzelnes Unternehmen mit überlappenden Jahresfenstern kann nichts belegen
([6](#6-grenzen-des-modells)). Um die Frage zu beantworten, ob die Abweichung zwischen fairem Wert und Kurs als
Kaufsignal taugt, wurde das Modell (Version 2.7.1) auf alle Unternehmen angewendet
(`python -m app.pipeline.backtest`):

- **Stichtage:** jeweils der 15.11. der Jahre 2015 bis 2024. Mitte November sind die Berichte zum dritten
  Quartal eingereicht. Die zehn Jahreszeiträume überlappen sich nicht.
- **Unternehmen:** alle Mitglieder des S&P 500 am jeweiligen Stichtag (kein Survivorship-Bias bei der
  Auswahl), zusammen 5.001 Bewertungsversuche.
- **Ergebnis:** Mehrrendite = Kursrendite der Aktie in den 365 Tagen nach dem Stichtag minus die des S&P 500.
- **Auswertung** (`domain/evaluation.py`): Je Jahr werden die Unternehmen nach der Abweichung sortiert und in
  fünf gleich große Gruppen geteilt (Quintile, Q1 = laut Modell am günstigsten). Dazu die Mehrrendite je
  Indikation und die Rangkorrelation nach Spearman zwischen Abweichung und Mehrrendite je Jahr (+1: je
  günstiger laut Modell, desto besser lief die Aktie; 0: kein Zusammenhang).

4.535 Bewertungen waren möglich; 466 (9,3 %) brachen ab ([3.9](#39-nicht-bewertbare-unternehmen)), vor allem
weil die Schulden den Unternehmenswert übersteigen oder ein Verlust vor Steuern vorliegt. 41 Unternehmen hatten
ein Jahr später keinen Kurs mehr (Übernahme, Insolvenz) und fallen heraus. Es bleiben 4.494 Fälle:

| Quintil | n | Mehrrendite Mittel | Median | Anteil besser als Markt |
|---|---:|---:|---:|---:|
| Q1 (am günstigsten) | 902 | −3,1 % | −4,2 % | 43 % |
| Q2 | 898 | −5,1 % | −6,2 % | 39 % |
| Q3 | 901 | −5,0 % | −4,8 % | 42 % |
| Q4 | 898 | −3,1 % | −4,3 % | 42 % |
| Q5 (am teuersten) | 895 | −2,7 % | −4,2 % | 43 % |

| Indikation | n | Mehrrendite Mittel | Median | Anteil besser als Markt |
|---|---:|---:|---:|---:|
| Kaufen | 879 | −2,8 % | −4,1 % | 45 % |
| Halten (unterbewertet) | 377 | −4,1 % | −5,0 % | 41 % |
| Halten (überbewertet) | 615 | −3,0 % | −4,2 % | 43 % |
| Nicht kaufen | 2.623 | −4,2 % | −5,1 % | 41 % |

| Rangkorrelation | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | Mittel |
|---|---|---|---|---|---|---|---|---|---|---|---|
| alle | +0,12 | +0,02 | +0,01 | −0,14 | −0,17 | −0,03 | +0,12 | −0,08 | +0,01 | +0,07 | **−0,01** |
| FCFF-Pfad (3.442) | +0,10 | +0,02 | +0,03 | −0,15 | −0,14 | −0,09 | +0,06 | −0,04 | −0,11 | −0,02 | **−0,03** |
| FCFE-Pfad inkl. REITs und Versorger (1.052) | +0,19 | −0,02 | −0,01 | −0,11 | −0,11 | +0,10 | +0,31 | −0,17 | +0,37 | +0,40 | **+0,09** |

**Befund: Über ein Jahr hat die Abweichung keine Vorhersagekraft.** Die laut Modell günstigsten 20 % liefen
nicht besser als die teuersten (−3,1 % gegenüber −2,7 %, ohne erkennbare Reihenfolge über die Quintile), „Kaufen“
nur geringfügig besser als „Nicht kaufen“ (−2,8 % gegenüber −4,2 %). Die Rangkorrelation liegt im Mittel bei
null und wechselt von Jahr zu Jahr das Vorzeichen (positiv in 6 von 10 Jahren, im FCFF-Pfad in 4); das gilt für
beide Pfade.

**Stabilität über die Modellstufen.** Ältere Modellstufen (2.4 bis 2.6.0) ergaben dasselbe Bild: keine Reihenfolge über die
Quintile, Rangkorrelation um null; auch die Änderungen in 2.7 verschieben die Quintile nur um wenige Zehntel Prozentpunkte.
Der Befund hängt nicht an einzelnen Ausreißern oder Verfeinerungen.

Drei Beobachtungen: (1) **Alle Gruppen liegen hinter dem S&P 500.** Der Index ist nach Börsenwert gewichtet, die Auswertung
zählt jedes Unternehmen gleich; aussagekräftig ist der Vergleich der Gruppen untereinander. (2) **Das Modell hält die meisten
Aktien für zu teuer:** 61 % der Fälle fallen in „Nicht kaufen“, 18 % in „Kaufen“ (Apple ist kein Einzelfall,
[5.2](#52-fallbeispiel-apple-zum-16102024)). (3) **Auswahl:** Es fehlen die 9,3 % nicht bewertbaren Unternehmen
([3.9](#39-nicht-bewertbare-unternehmen)).

Der Befund passt zur Unterscheidung zwischen Wert und Preis: Eine Bewertung sagt, was ein Unternehmen wert ist, nicht, wann
sich der Kurs diesem Wert annähert. Ob sich das über längere Haltedauern anders darstellt, zeigt der folgende Abschnitt.

**Längere Haltedauer und Dividenden** (`--jahre 3`, `--jahre 5`, `--mit-dividenden`; dieselben gespeicherten
Bewertungen, keine neue Rechnung). Mit Dividenden wird die Aktie mit dem bereinigten Schlusskurs (`adjClose`)
gerechnet; der Vergleichsindex S&P 500 enthält keine Dividenden, die Mehrrendite ist deshalb um dessen
Dividendenrendite zu hoch, in jedem Jahr für alle Aktien gleich. Aussagekräftig bleibt der Vergleich der Gruppen
untereinander. Es zählen nur Stichtage, deren Zeitraum in den Kursdaten (bis 06/2026) endet: bei drei Jahren die
Stichtage 2015 bis 2022, bei fünf Jahren 2015 bis 2020. Die Zeiträume überlappen sich, die Jahre sind also nicht
unabhängig.

| Haltedauer | Rendite | n | Q1 (am günstigsten) | Q5 (am teuersten) | Kaufen | Nicht kaufen | Rangkorrelation (Mittel) | Jahre mit positiver Korrelation |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1 Jahr | Kurs | 4.494 | −3,1 % | −2,7 % | −2,8 % | −4,2 % | −0,01 | 6 von 10 |
| 1 Jahr | mit Dividenden | 4.494 | −0,7 % | −1,0 % | −0,4 % | −2,3 % | +0,00 | 6 von 10 |
| 3 Jahre | Kurs | 3.492 | −10,5 % | −11,3 % | −11,8 % | −12,3 % | +0,01 | 6 von 8 |
| 3 Jahre | mit Dividenden | 3.492 | −2,0 % | −4,9 % | −3,2 % | −5,3 % | +0,02 | 6 von 8 |
| 5 Jahre | Kurs | 2.516 | −19,3 % | −15,7 % | −20,0 % | −16,0 % | −0,01 | 2 von 6 |
| 5 Jahre | mit Dividenden | 2.516 | −1,8 % | −2,4 % | −2,3 % | −1,3 % | +0,01 | 2 von 6 |

(Mittlere Mehrrendite je Gruppe. Die Mediane liegen bei drei und fünf Jahren weit darunter, bei fünf Jahren mit
Dividenden zwischen −20 % und −30 %: Wenige Aktien mit sehr hohen Renditen heben den Mittelwert; die meisten
Aktien liegen deutlich hinter dem kapitalgewichteten Index.)

**Befund: Auch über drei und fünf Jahre und mit Dividenden zeigt sich keine Vorhersagekraft.** Bei drei Jahren
mit Dividenden liegt die günstigste Gruppe im Mittel vor der teuersten (−2,0 % gegenüber −4,9 %), bei fünf Jahren
dreht sich das Bild ohne erkennbare Reihenfolge, und „Kaufen“ liegt hinter „Nicht kaufen“. Die Rangkorrelation
bleibt in allen sechs Auswertungen zwischen −0,01 und +0,02. Eine stabile Aussage für längere Haltedauern lässt sich
damit nicht ableiten ([7](#7-fazit-und-ausblick)).

**Sensitivität der eigenen Parameter der Umsatzmethode (2.7.0).** Schwelle (20 %), Obergrenze des Startwachstums
(30 %) und Dauer des vollen Wachstums (5 Jahre) sind Entscheidungen dieses Projekts. Um zu zeigen, ob das Ergebnis von
ihnen abhängt, wurde der Rückblick (10 Stichtage, 1 Jahr, Kurs) mit je einem geänderten Wert neu gerechnet. Die
Messung läuft über die Datendateien ohne Datenbank und weicht daher in der dritten Stelle vom Hauptlauf ab (4.485
statt 4.494 Fälle).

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
[3.8](#38-verfeinerungen-des-modells)), nicht der Vorhersagegüte.

---

### 5.6 Vergleich mit externen Bewertungen und getestete Alternativen

Die Validierung gegen das WI-Projekt (5.1) prüft die Rechnung, nicht die Höhe der Werte. Dafür wurden die Werte mit zwei
externen Quellen verglichen. Beide sind Einzelfälle und kein Test; es gibt keinen „wahren“ Wert, mit dem sich die Modelle
messen ließen.

**Damodaran, gleicher Stichtag (08.02.2024).** In seinem Beitrag [The Seven Samurai](https://aswathdamodaran.blogspot.com/2024/02/the-seven-samurai-how-big-tech-rescued.html)
(08.02.2024) nennt er Wert und Kurs je Aktie der sieben größten Techkonzerne. Die Tabelle zeigt Wert geteilt durch Kurs; der
Kurs von Nvidia (680 \$) liegt vor dem Split von 10:1 (Juni 2024); deshalb wird das Verhältnis verglichen und nicht der
Wert je Aktie.

| | Apple | Microsoft | Alphabet | Amazon | Meta | Nvidia | Tesla |
|---|---:|---:|---:|---:|---:|---:|---:|
| Damodaran | 0,94 | 0,88 | 0,95 | 0,92 | 0,98 | 0,64 | 0,99 |
| dieses Modell (2.7.1) | 0,62 | 0,52 | 1,11 | 0,69 | 1,22 | 0,66 | 1,19 |

Das Modell liegt bei Apple, Microsoft und Amazon 25 bis 35 Prozentpunkte unter Damodaran, bei Alphabet, Meta und Tesla 15 bis 25
darüber; Nvidia trifft die Umsatzmethode fast genau. Seine Eingaben stehen in den Excel-Dateien
[Apple](https://pages.stern.nyu.edu/~adamodar/pc/blog/Apple2024.xlsx) und [Microsoft](https://pages.stern.nyu.edu/~adamodar/pc/blog/MSFT2024.xlsx)
(Blatt „Input sheet“): Umsatzwachstum 7,5 % (Apple) bzw. 15 % (Microsoft) für fünf Jahre mit anschließendem Auslaufen, Zielmarge
36 % bzw. 45 %, Umsatz ÷ Kapital 5 bzw. 3, Dauerwachstum gleich dem risikolosen Zins (4,08 %, kein Override), Kapitalkosten
der stabilen Phase 8,0 % bzw. 8,4 % mit gleitendem Übergang in Jahr 6 bis 10 und eine Kapitalrendite der stabilen Phase von 15 %
(Override, Standard wäre der Kapitalkostensatz). Wachstum und Marge setzt er je Unternehmen als Annahme; dieses Modell leitet
beides aus den Berichten der Vergangenheit ab.

**Morningstar.** Laut den Analystenberichten von Morningstar lag der faire Wert von
[Apple](https://invest.firstrade.com/ms/equity_reports/sr/2024/0P000000GY_20241031_RT.pdf) am 31.10.2024 bei 200 \$ (Kurs 225,91 \$;
dieses Modell: 116 \$) und der von [Coca-Cola](https://invest.firstrade.com/ms/equity_reports/sr/2024/0P000001BW_20241023_RT.pdf)
am 23.10.2024 bei 64 \$ (Kurs 68,01 \$; dieses Modell: 27 \$). Für Coca-Cola nennt Morningstar mittleres einstelliges Umsatzwachstum
und eine operative Marge „in den niedrigen Dreißigern“; das Modell rechnet mit einer Marge von 22,2 % und, aus der Reinvestition
abgeleitet, mit knapp 1 % Wachstum.

**Befund.** Der Median der 470 bewerteten Unternehmen liegt am 16.10.2024 bei 57 % des Kurses (18 % der Werte auf oder über dem
Kurs). Damodaran sah die sieben Techkonzerne im Februar 2024 im Schnitt etwa 9 % unter dem Kurs, Morningstar den US-Markt im August
2024 bei einem Verhältnis von Kurs zu fairem Wert von [1,02](https://www.morningstar.com/markets/september-2024-us-market-outlook-tailwinds-offsetting-headwinds).
Das Modell liegt also systematisch unter den externen Werten. Eine wesentliche Ursache ist die Datenlage: Der Datenbestand enthält Berichte und Kurse, aber keine
Erwartungen zu Wachstum, Marge und Geschäftsbereichen. Wo Damodaran sie als Annahme setzt, leitet das Modell sie mechanisch aus der
Vergangenheit ab. Bei 152 von 470 Unternehmen ist das so abgeleitete Startwachstum null oder negativ (Aktienrückkäufe, geringe
Nettoinvestitionen); dann gilt auch ein Dauerwachstum von 0 %, weil es höchstens so groß sein darf wie das Startwachstum.

**Getestete Alternativen** (16.10.2024, 500 Mitglieder; Gegenproben ohne Änderung am Modell, die Rechenskripte gehören nicht zum
Repository):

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

Die Rangkorrelationen stammen aus dem Rückblick über zehn Stichtage (4.485 bis 4.494 Fälle) und unterscheiden sich nicht von null;
Unterschiede von ±0,01 sind Rauschen. Einzelheiten zu den Varianten A und B: Bei A steigen etwa Netflix (0,09 → 0,61), Cencora
(0,13 → 1,15) und Amgen (0,18 → 0,46), andere sinken (EQT 0,91 → 0,26, DuPont 0,40 → 0,19), 104 Werte ändern sich um mehr als 1 %,
Gen Digital und Wynn werden unbewertbar. B macht Bristol-Myers, Caesars, 3M, Newmont und Stanley Black & Decker bewertbar. Der
WI-Abgleich und alle 98 Tests bestehen mit A und B; bei „Dauerwachstum = Zins“ ändert sich der WI-Wert von Apple, sodass dort ein
Schalter nötig wäre.

**Entscheidung.** Das Modell bleibt bei Version 2.7.1. Die einzige durch Damodarans Excel-Dateien belegte Änderung („Dauerwachstum =
Zins“) hebt den Median nur von 0,57 auf 0,62; keine Variante schließt den Abstand zu den externen Bewertungen (etwa 0,9 bis 1,0), weil
dafür Erwartungen zu Wachstum und Marge fehlen, und keine verändert die fehlende Vorhersagekraft. Der Aufwand (neue Version, neuer
Rückblick, Anpassung der Dokumentation) stünde in keinem Verhältnis zum Nutzen. Die Regel `min(Zins, Startwachstum)` ist
strenger als Damodarans Standard; sie stammt aus dem WI-Projekt (3.18) und bleibt als dokumentierte Grenze bestehen
([6](#6-grenzen-des-modells)). Die offenen Fragen sind Gegenstand der Weiterführung in der Bachelorarbeit ([7](#7-fazit-und-ausblick)).

---

## 6 Grenzen des Modells

**Daten und Stichtag**

- **Einreichungsdatum und Korrekturen.** Das Einreichungsdatum ist vorsichtig (Zahlen sind oft Tage vorher per Pressemitteilung
  bekannt). FMP liefert die jeweils neueste Fassung eines Berichts, nicht die am Stichtag veröffentlichte.
- **Lückenhafter Zinsaufwand.** In rund 10 % aller Quartale fehlt der Zinsaufwand oder steht auf 0 (Apple weist ihn seit
  Ende 2023 nicht mehr getrennt aus); die Zinsdeckung und das synthetische Rating fallen dann zu gut aus.
- **Sektor und Branche aus dem heutigen Profil.** Änderungen der Zuordnung (z. B. die GICS-Neuordnung 2018) werden nicht
  berücksichtigt; das betrifft Branchenvergleich, Bottom-up-Beta und Nutzungsdauer der Forschung.
- **Falsche Fremddaten.** Einige Ticker tragen die Daten anderer Unternehmen (z. B. MON, STI, XL); sie sind nicht bewertbar
  und fehlen im Rückblick (kleine Verzerrung zugunsten der Überlebenden).

**Vereinfachungen gegenüber Damodaran** (Gründe: [methodik.md](docs/methodik.md), Abschnitt 10)

- **Normalisierung** schaut zurück und glättet Sprünge nur teilweise: Der Gewinn stammt aus den letzten vier Quartalen, die
  Marktrisikoprämie wechselt einmal im Jahr und erzeugt eine Stufe. Bei kaum reinvestierenden Unternehmen ergibt sich ein
  Startwachstum nahe null (Apple 2015 bis 2022).
- **Annahmen der Verfeinerungen.** Nutzungsdauer der Forschung je Branche statt je Unternehmen (eine Tabelle ohne Datum, die
  Zuordnung der FMP-Branchen ist eigen), nur der Bundessteuersatz, kein Marketing als Investition, Zinssatz der Leasingverträge
  aus dem Rating. Beta: grobe Vergleichsgruppe (FMP-Branche bzw. Sektor), keine Gewichtung nach Geschäftsbereichen, keine
  Kassenbereinigung, Kursreihen ohne Dividenden.
- **Median statt Durchschnitt, kein Verlustvortrag.** Damodaran bereinigt die Margen um einmalige Posten; die EBIT-Daten von FMP
  enthalten Sonderabschreibungen, die sich nicht herausrechnen lassen. Ein Durchschnitt würde von einzelnen Abschreibungsjahren
  bestimmt (APA: −5,5 % statt 21,7 % im Median); der Median verfolgt dasselbe Ziel. Ein Test mit Verlustvortrag änderte den Wert
  bei 39 von 43 normalisierten Unternehmen nicht und sonst um weniger als 1 %; vorhandene Vorträge stehen nicht in den Daten.
- **Eigenkapitalwert ≤ 0 bricht ab.** Damodaran bewertet solche Aktien als Option auf den Unternehmenswert; dafür fehlt die
  Laufzeit der Schulden.
- **Kein Ausfallrisiko.** Damodaran gewichtet den Fortführungswert mit der Überlebenswahrscheinlichkeit aus dem Rating und
  den Notverkaufswert mit der Ausfallwahrscheinlichkeit. Das Rating liegt vor, der Notverkaufswert nicht; das Modell
  unterstellt die Fortführung.
- **Keine sonstigen Ansprüche.** Pensionslücken und Klagerisiken werden nicht abgezogen; die Bilanzdaten enthalten sie nur in
  Sammelposten.
- **Kein Länderrisiko.** Damodaran bemisst es nach dem Ort der Geschäftstätigkeit; Umsätze je Region liegen nicht vor, alle
  Unternehmen erhalten die Marktrisikoprämie der USA.
- **Rohstoffpreise** werden nicht normalisiert, Damodaran rechnet Öl und Gas zusätzlich mit einem durchschnittlichen Ölpreis.
- **Lineare Konvergenz** ohne Konjunkturzyklen, Produktwechsel oder Krisen. Bricht der Gewinn eines nicht zyklischen
  Unternehmens ein, ohne dass die Marge negativ wird, sinkt der Wert weiter; Verluste unterhalb des EBIT führen zum Abbruch.

**Zyklus und Wachstum (2.5 bis 2.7)**

- **Zykluserkennung über das Umsatz-Beta.** Die Konjunkturreihe ist das mittlere Umsatzwachstum der S&P-500-Mitglieder; die
  Grenzen 2,5 und 0,5 sind Annahmen. Corona-Jahre können ein Unternehmen zyklisch erscheinen lassen (Reise, Pfizer). Airlines
  werden erkannt, Aptiv, PulteGroup und D.R. Horton nicht; Versicherer haben im Eigenkapitalpfad keine Zyklusprüfung.
  Getestet und nicht übernommen: lockerere Schwellen (erfassen auch Google, Abbott, Mastercard, senken die Zahl der Werte über
  +100 % nur von 13 auf 11) und der gesetzliche Steuersatz bei Steuerertrag (Aptiv 221 \$ → 217 \$, unerklärter Ausreißer bei Wynn).
  Eine bessere Regel wäre eine eigene Entwicklung und keine Damodaran-Vorgabe.
- **Hohe Werte.** Am 16.10.2024 liegen 13 von 470 Werten mehr als 100 % über dem Kurs (Everest +217 %, Aptiv +214 %, Arch Capital
  +182 %, United +167 %, Delta +157 %, Lululemon +137 %); bei Lululemon und Paycom trägt ein langes Wachstum bei einem
  Endwertanteil über 80 %.
- **Schnell wachsende Unternehmen (seit 2.7.0 teilweise über den Umsatz).** Die Umsatzmethode greift bei nachhaltigem
  Umsatzwachstum über 20 % (Minimum aus 3 und 5 Jahren) und nicht bei zyklischen Unternehmen; am 16.10.2024 betrifft das 14
  Unternehmen (Palo Alto −87 % → −34 %, Nvidia −62 % → −2 %, ServiceNow −80 % → −39 %). Netflix und Palantir erreichen die
  Schwelle nicht (Netflix wächst zu langsam, Palantir hat weniger als sechs Jahre Daten) und bleiben um −90 % unterbewertet.
  **Grenze:** Beim Über- oder Unterschreiten der Schwelle wechselt die Methode. Im Verlauf von zwölf Wachstumsunternehmen
  (2017–2024) liegen 23 von 92 Sprüngen über 25 % an einem solchen Wechsel, und die Zahl der Sprünge nimmt gegenüber dem alten
  Verfahren zu (Epam 2 → 7, Fortinet 3 → 6). Schwelle, Obergrenze und Dauer sind Projektentscheidungen; ihre Sensitivität zeigt
  [5.5](#55-systematischer-rückblick).

**Versorger, REITs und Finanzwerte**

- **Versorger und REITs (seit 2.7.0 über die Ausschüttungen).** Das Dividendenmodell bewertet am 16.10.2024 12 Unternehmen
  zusätzlich (u. a. Dominion, DTE, Edison, Crown Castle, Digital Realty) und hebt die Mehrzahl der Versorger auf −5 bis −40 %
  gegenüber dem Kurs (Median der geänderten Werte −43 % statt −81 %). SBA Communications (negatives Eigenkapital) ist nicht
  bewertbar. **REITs bleiben weit unter dem Kurs** (Realty Income −80 %, Welltower −90 %, Prologis −72 %): Ihr
  Jahresüberschuss ist durch Abschreibungen gedrückt und übersteigt bei manchen nicht die Ausschüttung (Realty Income:
  negatives Gewinnwachstum, Endwert-FCFE 0,7 statt 2,4 Mrd. \$). Funds from Operations (FFO) würden das beheben, werden aber nicht
  verwendet, weil sich ihr Einsatz durch Damodaran nicht belegen ließ.
- **Liste der Nicht-Banken (offen, mit dem Betreuer abzustimmen).** Visa, Mastercard, PayPal, Global Payments, Börsen,
  Datenanbieter und Versicherungsmakler (17 Unternehmen) werden wie Industrieunternehmen bewertet (FCFF), nicht wie Banken
  (FCFE). Das weicht vom WI-Projekt ab, das nur nach dem Sektor unterscheidet, und folgt Damodaran (Kap. 9). Die Abgrenzung ist
  eine Einzelfallentscheidung dieses Projekts und verändert Werte deutlich (Visa 113 → 240 \$, Mastercard 218 → 311 \$,
  Moody's 243 → 135 \$); Grenzfälle wie Ratingagenturen sind diskutierbar. Die Liste ist klein (`NON_BANK_TICKERS`,
  `NON_BANK_INDUSTRIES` in `app/domain/valuation.py`) und lässt sich ohne weitere Änderung anpassen.

**Prüfung und Darstellung**

- **Rückblick je Unternehmen ist kein Test.** Er vergleicht mit dem S&P 500, bleibt aber die Betrachtung eines einzelnen
  Unternehmens mit überlappenden Zeiträumen und ohne Risikobereinigung. Bei Apple lag die Richtung des Modells an 15 von 36
  Stichtagen richtig (die Aktie schlug den Markt an 30 von 36), bei JPMorgan an 24 von 36 (Modell 2.6.0); bei überlappenden
  Fenstern kann beides Zufall sein. Ob Modell 2.x treffsicherer ist als der WI-Rechenweg, ist **nicht belegt**; belegt ist nur,
  dass es stabiler ist. Die Auswertung über alle Unternehmen steht in [5.5](#55-systematischer-rückblick).
- **Systematischer Rückblick.** Gerechnet über 1, 3 und 5 Jahre, mit und ohne Dividenden, aber ohne Risikobereinigung und gegen
  einen nach Börsenwert gewichteten Index; die nicht bewertbaren Unternehmen (9,3 % der Fälle) fehlen.
- **Ampelgrenzen des Investment-Checks sind Annahmen.** Die Grenzen (z. B. 2 %-Punkte Abstand zu den Kapitalkosten, 125 %
  Ausschüttung) sind begründet, aber nicht empirisch kalibriert; das Gesamturteil ersetzt keine eigene Prüfung.
- **Das Warum nur bis zu den Zahlen.** Die Tooltips zeigen, welcher Baustein einen Wert bewegt hat; die Ursachen dahinter stehen
  nicht in den Daten. Bei Kasse und Schulden bleibt ein Posten „Übriges“, und wegen abgeschnittener Beträge kann die Summe der
  Bausteine um 0,1 von der Veränderung abweichen. Die Grafiken des Investment-Checks zeigen die ausgewiesenen Zahlen ohne die
  Anpassungen der Verfeinerungen, der Rechenweg zeigt sie als eigene Zeile.

---

## 7 Fazit und Ausblick

Ziel der Arbeit war die Umsetzung des im WI-Projekt entworfenen DCF-Modells als nachvollziehbare,
stichtagsgenaue Anwendung. Die Rechenlogik gibt die Werte des WI-Projekts bis auf Rundungsdifferenzen wieder
und ist durch automatische Tests abgesichert. Jede Bewertung verwendet ausschließlich Daten, die am Stichtag bekannt waren,
weist für jede Eingabe ihre Herkunft aus und wird unveränderlich gespeichert. Das Dashboard erklärt das
Ergebnis in Schritten, macht die Unsicherheit sichtbar und ordnet das Unternehmen zeitlich und innerhalb
seiner Branche ein. Der Investment-Check verdichtet dies zu einer Antwort auf die Frage, ob sich eine
Investition lohnt, und trennt dabei Preis und Qualität des Unternehmens.

Zwei fachliche Ergebnisse stehen im Vordergrund. Erstens die Wirkung des Stichtagsprinzips: Allein die korrekte
Abgrenzung der verfügbaren Informationen verschiebt den fairen Wert von Apple zum 16.10.2024 von 92,71 \$ auf
117,30 \$. Zweitens die Wirkung des Basisjahres: Mit normalisiertem Basisjahr und kapitalisierter Forschung nach Damodaran
ändert sich der faire Wert von Apple von einem Quartal zum nächsten im Median um 7,0 % und in neun Jahren nur zweimal
um mehr als 25 %, beide Male durch geänderte Eingaben (Wachstum und Zins 2019, Marktrisikoprämie und Zins zum
Jahreswechsel 2023/24).
Das Beispiel zeigt auch, dass die Bausteine zusammengehören: Normalisierung ohne Kapitalisierung der Forschung
hätte Apple ein Wachstum von null unterstellt.

Ein drittes Ergebnis betrifft die Grenzen des Ansatzes. Der systematische Rückblick über 4.494 Bewertungen
aller S&P-500-Unternehmen von 2015 bis 2024 zeigt, dass ein nach Damodaran umgesetztes Modell nicht anzeigt,
welche Aktie im folgenden Jahr besser abschneidet als der Markt: Die laut Modell günstigsten 20 % liefen nicht
besser als die teuersten, die Rangkorrelation liegt im Mittel bei −0,01 ([5.5](#55-systematischer-rückblick)).
Daran änderten auch die Verfeinerungen der Versionen 2.5, 2.6 und 2.7 nichts, auch nicht eine Haltedauer von drei oder fünf Jahren mit Dividenden.
Das ist kein Widerspruch zur Methode: Eine DCF-Bewertung schätzt den Wert eines Unternehmens aus
seinen Cashflows, sie sagt aber nicht, wann sich der Kurs diesem Wert annähert. Bei
Apple stieg der faire Wert des Modells vom 16.10.2016 bis zum 16.10.2024 von 37,05 \$ auf 120,94 \$
(× 3,3), der Kurs von 29,41 \$ auf 231,78 \$ (× 7,9; splitbereinigt). Das Modell stufte die Aktie 2016 als
Kauf ein (+26 %) und lag damit über acht Jahre richtig; da der Kurs aber weit stärker stieg als der aus den
Cashflows abgeleitete Wert, gilt sie seit einigen Jahren als überbewertet (2024: −48 %), und der Rückblick
über jeweils ein Jahr zählt das als Fehler. Ob die Markteinschätzung oder das Modell langfristig recht
behält, lässt sich mit einer Haltedauer von einem Jahr nicht entscheiden. Das Ergebnis ist deshalb als Befund
zu lesen: Der faire Wert ist eine begründete Orientierung, kein Kurssignal.

Mögliche Erweiterungen:

- **Weitere Anpassungen nach Damodaran:** Marketingaufwand als Investition, Kapitalkosten, die in Jahr 6 bis 10
  auf die der stabilen Phase gleiten, und ein auch um die Kasse bereinigtes Beta. Alle drei gehen mit den
  vorhandenen Daten; in einer Testrechnung mit 132 Unternehmen änderte der Übergang der Kapitalkosten die Werte
  im Median kaum (−0,4 %), einzeln aber um bis zu 30 %.
- **Rückblick gegen einen gleich gewichteten Index und gegen eine einfache Vergleichsregel.** Längere Haltedauern
  und Dividenden sind umgesetzt ([5.5](#55-systematischer-rückblick)). Offen ist der Vergleich gegen SPXEW (liegt vor)
  und gegen eine einfache Vergleichsregel mit Multiplikatoren (z. B. Kurs-Gewinn-Verhältnis).
- **Typabhängige Parameter** für Declining-Unternehmen und eine Ausfallwahrscheinlichkeit, wie im WI-Projekt in Kap. 9.5
  skizziert. Growth und Young Growth sind seit 2.7.0 über die Umsatzmethode umgesetzt.
- **Niveau der Werte und Annahmen nach Jahr 10** (Bachelorarbeit): Wie stark hängt der faire Wert von Dauerwachstum und stabiler
  Kapitalrendite ab, und welche Einstellung passt am besten zu externen Referenzbewertungen? Erste Gegenproben stehen in
  [5.6](#56-vergleich-mit-externen-bewertungen-und-getestete-alternativen).
- **Evaluation der Zyklusbereinigung** (Bachelorarbeit): Verbessert die Normalisierung über den Zyklus die
  Bewertung zyklischer Unternehmen? Dazu Rohstoffpreise (WTI-Ölpreis bei FRED) und eine Zyklusbereinigung im
  FCFE-Pfad für Versicherer.
- **Optionsbewertung des Eigenkapitals** für Unternehmen, deren Schulden den Unternehmenswert übersteigen. Das
  Dividendenmodell für Versorger und REITs ist seit 2.7.0 umgesetzt; offen ist ein FFO-Ansatz für REITs, dessen Verwendung durch Damodaran sich nicht belegen ließ.
- **Bankspezifische Datenquellen** (regulatorisches Eigenkapital) für den FCFE-Pfad.
- **Ursachen verlinken.** Für das Warum hinter den Zahlen könnte jeder Tooltip auf den Geschäftsbericht des
  Jahres verweisen: Die Rohdateien enthalten dazu einen Link zur SEC (`finalLink`), der beim Import bisher
  verworfen wird.

---

## 8 Installation und Bedienung

### Voraussetzungen

- Docker Desktop (Windows/macOS) bzw. Docker Engine mit Compose-Plugin (Linux)
- Die Rohdaten (siehe [2.4](#24-datengrundlage)); sie sind aus Lizenz- und Größengründen nicht im Repository
  enthalten.

### 1. Repository klonen

```powershell
git clone <repository-url>
cd dcf
```

### 2. Rohdaten ablegen

```text
data/
├── sp_data_09-2026/                    Inhalt des FMP-ZIP-Exports
│   ├── AAPL_IncomeStatement.json
│   ├── AAPL_CashflowStatement.json
│   ├── AAPL_BalanceSheet.json
│   ├── AAPL_eod_prices.json
│   ├── AAPL_Profile.json
│   └── …
├── ^GSPC.json                          S&P 500, für die Beta-Regression
├── ^VIX.json                           nicht verwendet
├── SPXEW.json                          nicht verwendet
├── RiskFreeRate (1960-2026).xlsx
├── ERP-Excel (1960-2025).xlsx
└── ICR_Tabellen (1999-2026).xlsx
```

### 3. Zugangsdaten anlegen

```powershell
Copy-Item .env.example .env
```

Danach in `.env` eigene Passwörter eintragen. Die Datei wird nicht eingecheckt.

### 4. Starten

```powershell
docker compose up -d --build
docker compose ps          # beide Dienste müssen "healthy" sein
```

### 5. Daten importieren (einmalig)

```powershell
docker compose run --rm app python -m app.importer                 # Profile, Berichte, Tageskurse
docker compose run --rm app python -m app.importer.market_data     # Zins, Marktrisikoprämie, ICR-Tabelle (Excel)
docker compose run --rm app python -m app.importer.index_changes   # Aufnahmen/Entfernungen im S&P 500
docker compose run --rm app python -m app.importer.index_prices    # S&P 500 für die Beta-Regression
```

Nach einem erneuten Import den App-Container neu starten (`docker compose restart app`), damit
zwischengespeicherte Werte neu berechnet werden.

### 6. Anwendung öffnen

<http://localhost:8501>

Auf der Startseite **Investment-Check** Unternehmen und Stichtag wählen und **Bewerten** klicken. Die Seiten
Rechenweg und Branche beziehen sich auf diese Auswahl. Die **Bewertungsübersicht** hat einen
eigenen Stichtag; ein Klick auf eine Zeile öffnet das Unternehmen im Investment-Check. Beim ersten Aufruf eines Unternehmens
werden einmalig alle Quartalsbewertungen berechnet (Verlauf und Kapitalkosten früherer Jahre); das
dauert etwa eine halbe Minute und zeigt einen Fortschrittsbalken.

Bewertung über die Kommandozeile:

```powershell
docker compose run --rm app python -m app.pipeline AAPL 2024-10-16
```

Systematischer Rückblick über alle S&P-500-Unternehmen (einmalig, bei uns rund vier Minuten; abbrechen und
neu starten ist möglich):

```powershell
docker compose run --rm app python -m app.pipeline.backtest                  # bewerten und auswerten
docker compose run --rm app python -m app.pipeline.backtest --nur-auswertung # nur auswerten
```

### 7. Tests ausführen

```powershell
docker compose run --rm app python -m app.domain.check_valuation   # Abgleich mit dem WI-Projekt
docker compose run --rm app python -m pytest app/tests -q -p no:cacheprovider         # automatische Tests
```

---

## 9 Hinweis zur Nutzung von KI

> Bei der Programmierung wurde der KI-Assistent Claude (Anthropic) eingesetzt, unter anderem für
> Codevorschläge, Fehlersuche, den Entwurf der Diagramme, der Seite Investment-Check und der Verfeinerungen
> nach Damodaran (teils als vollständige Dateien), für die Prüfung der Ausreißer und Testrechnungen sowie für
> Entwürfe und die Durchsicht dieser Dokumentation. Die Erklärungstexte im Dashboard erzeugt keine KI; sie
> entstehen nach festen, offengelegten Regeln aus den Daten ([3.10](#310-herkunft-der-erklärungen)). Alle Vorschläge wurden
> von mir geprüft, angepasst, selbst eingefügt und getestet. Fachliche Entscheidungen (Bewertungsmodell,
> Stichtagsregeln, Annahmen) habe ich selbst getroffen und in dieser Dokumentation begründet.

---

## 10 Literaturverzeichnis

Eichner, P. (2026): *Unternehmensbewertung mit Hilfe der DCF-Methode nach Aswath Damodaran.* WI-Projekt, Technische Hochschule Köln.

Damodaran, A. (2017): *Narrative and Numbers. The Value of Stories in Business.* New York: Columbia University
Press.

Damodaran, A. (2024): *The Little Book of Valuation.* Updated Edition. Hoboken: John Wiley & Sons.

Damodaran, A. (2025): *Investment Valuation.* 4. Aufl. Hoboken: John Wiley & Sons.

Damodaran, A. (o. J. a): *Implied Equity Risk Premiums.* NYU Stern.
<https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/implprem.html>.

Damodaran, A. (o. J. b): *Ratings, Interest Coverage Ratios and Default Spreads.* NYU Stern.
<https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/ratings.html>.

Damodaran, A. (o. J. c): *More on normalizing earnings.* NYU Stern.
<https://pages.stern.nyu.edu/~adamodar/New_Home_Page/valquestions/normearn.htm>.

Damodaran, A. (o. J. d): *R&D Converter* (R&DConv.xls). NYU Stern.
<https://pages.stern.nyu.edu/~adamodar/pc/R&DConv.xls>.

Docker Inc. (o. J.): *Docker Documentation.* <https://docs.docker.com/>.

Federal Reserve Bank of St. Louis (o. J.): *10-Year Treasury Constant Maturity Rate (DGS10).* FRED.
<https://fred.stlouisfed.org/series/DGS10>.

Financial Modeling Prep (o. J.): *Financial Data & Stock Market API.* <https://site.financialmodelingprep.com>.

Koller, T.; Goedhart, M.; Wessels, D. (2020): *Valuation. Measuring and Managing the Value of Companies.*
7. Aufl. Hoboken: John Wiley & Sons.

Martin, R. C. (2018): *Clean Architecture. Das Praxis-Handbuch für professionelles Softwaredesign.* Frechen: mitp.

MongoDB, Inc. (o. J.): *MongoDB Documentation.* <https://www.mongodb.com/docs/>.

Snowflake Inc. (o. J.): *Streamlit Documentation.* <https://docs.streamlit.io/>.

U.S. Securities and Exchange Commission (o. J.): *Form 10-Q General Instructions* und *Form 10-K General
Instructions* (Einreichungsfristen). <https://www.sec.gov/files/form10-q.pdf>,
<https://www.sec.gov/files/form10-k.pdf>.
