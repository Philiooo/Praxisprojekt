"""DCF-Bewertung nach Damodaran – Rechenweg aus dem WI-Projekt, Kapitel 3–5.

Reine Rechenlogik ohne Datenbank. Zinssätze und Quoten als Dezimalzahl (4,02 % = 0.0402).
Formelnummern in den Kommentaren beziehen sich auf das WI-Projekt.

Weiterentwicklung gegenüber dem WI-Projekt (Modell 2.0, nach Damodaran):
- Normalisiertes Basisjahr: Reinvestitionsquote und Rendite als Durchschnitt über fünf Jahre (PastYear).
- Forschung und Entwicklung wird kapitalisiert (research_asset); Nutzungsdauer je Branche nach Damodaran
  (Modell 2.1, Tabelle in rd_life.py).
- Der Steuersatz läuft vom effektiven auf den gesetzlichen Satz (marginal_tax_rate).
- Die stabile Kapitalrendite wird am WACC der stabilen Phase begrenzt, nicht am heutigen WACC (Modell 2.2, WI 9.5.6).
- Das Beta ist ein Bottom-up-Beta der Branche (Modell 2.3, domain/beta.py); hier geht es als fertige Eingabe ein.
- Ist das investierte Kapital <= 0, gilt die Kapitalrendite aus Umsatz ÷ Kapital der Branche (Modell 2.4).
- Zyklische Unternehmen: Die Marge läuft in 3 Jahren auf den Median über 10 Jahre; Reinvestitionsquote und Rendite
  sind ebenfalls Mediane über 10 Jahre statt Summen über 5 (Modell 2.5, domain/cycle.py, cycle_base).
- Die stabile Rendite ist mindestens so hoch wie die Kapitalkosten der stabilen Phase (Modell 2.5, Damodaran);
  ein Eigenkapitalwert <= 0 ergibt den fairen Wert 0 $ (NEGATIVE_EQUITY, seit 2.8.3; vorher Abbruch).
- Leasing (Modell 2.5.5): Die Schulden von FMP enthalten die Leasingschulden bereits. Wie bei Damodaran wird darum der
  Zinsanteil der Leasingraten zum EBIT addiert (lease_interest), sonst zählte das Leasing doppelt.
- Minderheitsanteile und Vorzugsaktien gehören nicht den Stammaktionären und werden vom Eigenkapitalwert abgezogen
  (Modell 2.5.5, Damodaran).
- Modell 2.6.0: (1) Wird das Startwachstum gedeckelt, sinkt die Reinvestitionsquote mit (cap_reinvestment): Quote =
  Wachstum ÷ ROC. (Wertpapiere bleiben wie im WI-Projekt im investierten Kapital, siehe docs/methodik.md Abschnitt 10.)
  (2) Zahlungsnetzwerke, Börsen, Datenanbieter und Versicherungsmakler zählen nicht als Banken (is_non_bank_financial).
- Modell 2.8.0, vier Angleichungen an Damodaran, jede mit eigenem Schalter (Standard: aus, damit der WI-Abgleich gilt):
  (1) stable_growth_is_rf: Dauerwachstum = risikoloser Zins (statt min(Zins; Startwachstum)); (2) glide_cost_of_capital:
  die Kapitalkosten gleiten in Jahr 6 bis 10 auf die der stabilen Phase (kumulierte Abzinsungsfaktoren); (3) Marketing
  (mk_*) wird wie die Forschung als Investition kapitalisiert; (4) das kassenbereinigte Beta steckt in inputs.py.
- Modell 2.8.1 und 2.8.2: Marketing zählt nur, wenn FMP es über Nutzungsdauer + Normalisierungsjahre (8 Jahre) positiv ausweist;
  negative Werte (GE) und Reihen mit Lücken (Sysco) sind sonst Datenfehler, die den Wert verzerren.
Fehlen diese Angaben in den Eingaben, rechnen value_fcff und value_fcfe exakt wie im WI-Projekt – so bleibt der
Abgleich mit den WI-Tabellen (check_valuation.py) gültig.
"""

from dataclasses import dataclass, replace
from statistics import median

from app.domain.cycle import CYCLE_YEARS, margin_path

FORECAST_YEARS = 10           # Prognosezeitraum, Kap. 5.1.3
EXCESS_RETURN_CAP = 0.05      # stabile Rendite höchstens Kapitalkosten (der stabilen Phase) + 5 Prozentpunkte (3.17, 3.22)
BETA_STABLE = 1.0             # Beta in der stabilen Phase, Kap. 3.4
SIGNAL_THRESHOLD = 0.20       # Grenze der vierstufigen Indikation, Tab. 6.3
REPORT_DELAY_DAYS = 45        # Ersatzregel ohne Einreichungsdatum: Quartal gilt 45 Tage nach Quartalsende als bekannt
MAX_START_GROWTH = 0.15       # Obergrenze für das Startwachstum (Sicherheitsnetz gegen Ausreißer)
MIN_STABLE_GROWTH = 0.0       # Untergrenze für das Dauerwachstum: kein Schrumpfen bis in alle Ewigkeit
NORMALIZATION_YEARS = 5       # Basisjahr normalisieren: Durchschnitt über so viele Jahre (Damodaran: 5 bis 10)
MIN_NORMALIZATION_YEARS = 3   # mit weniger Jahren wird nicht normalisiert (einzelnes Basisjahr wie im WI-Projekt)
RD_LIFE_YEARS = 5             # Nutzungsdauer der F&E, wenn die Branche unbekannt ist (je Branche: rd_life.py)
MARKETING_LIFE_YEARS = 3      # Modell 2.8.0: Nutzungsdauer des Marketings; eigene Annahme, Damodaran nennt keine Tabelle dafür
COST_GLIDE_FROM = 5           # Modell 2.8.0: bis Jahr 5 gelten die heutigen Kapitalkosten, danach gleiten sie auf die stabilen
US_TAX_RATES = ((2018, 0.21), (1993, 0.35))   # gesetzlicher US-Körperschaftsteuersatz (Bund): (gültig ab Jahr, Satz)
# Modell 2.7.0, Wachstumsunternehmen (Damodaran, Little Book Kap. 5 und 6): Wer nachhaltig schnell wächst, wird über den
# Umsatz bewertet: Umsatzwachstum (nachhaltig: Minimum aus 3 und 5 Jahren, höchstens GROWTH_START_CAP) hält GROWTH_HIGH_YEARS Jahre und
# läuft dann linear auf das Dauerwachstum; die Marge nähert sich in GROWTH_MARGIN_YEARS Jahren der Zielmarge der Branche
# (nie darunter, wenn sie heute höher liegt); Reinvestition = Umsatzzuwachs ÷ Umsatz je Kapital der Branche. Aus Kapital
# und Gewinn ergibt sich die Kapitalrendite in Jahr 10; sie bestimmt (begrenzt wie bisher) die stabile Phase.
GROWTH_TRIGGER = 0.20            # nachhaltiges Umsatzwachstum p. a., ab dem die Umsatzmethode gilt
GROWTH_START_CAP = 0.30          # höchstes Startwachstum der Umsatzmethode
GROWTH_HIGH_YEARS = 5            # Jahre mit dem vollen Startwachstum
GROWTH_MARGIN_YEARS = 5          # Jahre bis zur Zielmarge
MODEL_VERSION = "2.8.3"       # bei jeder Änderung an Formeln oder Parametern erhöhen
# Modell 2.8.3: Ist der Eigenkapitalwert <= 0, ist die Aktie 0 $ wert (Abweichung −100 %). Aktionäre haften nur mit ihrer
# Einlage; Damodaran setzt den Wert dann auf null. Seine Erweiterung (Eigenkapital als Option auf den Unternehmenswert)
# setzt dieses Modell nicht um. Der rechnerische Eigenkapitalwert bleibt in der Überleitung (bridge) sichtbar.
NEGATIVE_EQUITY = "Schulden übersteigen den Unternehmenswert: fairer Wert auf 0 $ gesetzt (Aktie nie unter 0)"


class ValuationError(ValueError):
    """Bewertung mit den vorhandenen Daten nicht möglich (WI Kap. 6.2.3: Berechnung aussetzen)."""


# --------------------------------------------------------------------------- ICR -> synthetisches Rating


@dataclass(frozen=True)
class RatingClass:
    min_icr: float     # Untergrenze der Klasse (einschließlich)
    rating: str
    spread: float      # Default Spread als Dezimalzahl


def interest_coverage(ebit: float, interest_expense: float | None,
                      interest_income: float | None) -> tuple[float | None, str]:
    """ICR = EBIT / Zinsaufwand (3.14). Ersatzregel aus Kap. 7.2, wenn kein Zinsaufwand ausgewiesen ist:
    erst Zinsertrag als Nenner, sonst None (-> höchste Bonitätsstufe)."""
    if interest_expense and interest_expense > 0:
        return ebit / interest_expense, ""
    if interest_income and interest_income > 0:
        return ebit / interest_income, "Ersatzregel: Zinsertrag statt Zinsaufwand"
    return None, "kein Zinsaufwand ausgewiesen"


def synthetic_rating(icr: float | None, table: list[RatingClass]) -> tuple[str, float, str]:
    """Rating und Default Spread aus der ICR-Tabelle (Tab. 3.1). Tabelle absteigend nach min_icr sortiert.
    Rückgabe: (Rating, Spread, Hinweis)."""
    if icr is None:
        best = table[0]
        return best.rating, best.spread, "Fallback: kein Zinsaufwand -> höchste Bonitätsstufe"
    for row in table:
        if icr >= row.min_icr:
            return row.rating, row.spread, ""
    return table[-1].rating, table[-1].spread, ""


# --------------------------------------------------------------------------- Unternehmenstyp (Tab. 4.2)

FINANCIAL_SECTORS = {"financial services", "financial", "financials", "banking", "banks", "insurance"}

# Modell 2.6.0: Damodaran (Little Book, Kap. 9) meint mit Finanzunternehmen Banken, Versicherer, Investmentbanken und
# Vermögensverwalter, bei denen sich Schulden und Reinvestition nicht trennen lassen. Zahlungsnetzwerke, Börsen,
# Datenanbieter und Versicherungsmakler haben normale Schulden und Investitionen und werden wie Industrieunternehmen
# bewertet (FCFF). Abweichung von WI Abb. 4.1, die nur den Sektor betrachtet. Feste Liste statt der ganzen FMP-Branche
# "Credit Services", denn dort stehen auch Kreditgeber (American Express, Capital One).
NON_BANK_INDUSTRIES = {"financial - data & stock exchanges", "insurance - brokers"}
NON_BANK_TICKERS = {"V", "MA", "PYPL", "GPN"}
NON_BANK_GROUP = "Finanzdienstleister ohne Banken"     # eigene Vergleichsgruppe für Beta und Kapitalstruktur
FINANCIAL_SERVICES_SECTOR = "Financial Services"


# Modell 2.7.0: Damodaran bewertet Versorger und REITs über ihre Ausschüttungen (Dividendenmodell), weil Schulden,
# Investitionen und Cashflow bei ihnen nicht als freier Cashflow des Unternehmens taugen (hohe Investitionen, die über
# Schulden und neue Aktien bezahlt werden). Das vorhandene Eigenkapitalmodell (FCFE = Dividenden + Netto-Rückkäufe,
# abgezinst mit den Eigenkapitalkosten) ist dieses Modell. Regel nach Branche, nicht danach, ob die FCFF-Rechnung
# gelingt. Nicht dazu gehören Stromerzeuger ohne Regulierung (Independent Power Producers) und Immobiliendienstleister.
REIT_GROUP = "REITs"
UTILITY_GROUP = "Regulierte Versorger"
DIVIDEND_GROUPS = (REIT_GROUP, UTILITY_GROUP)


def dividend_group(sector: str | None, industry: str | None) -> str | None:
    """REITs oder regulierte Versorger (Dividendenmodell, Modell 2.7.0); sonst None."""
    sector, industry = (sector or "").strip().lower(), (industry or "").strip().lower()
    if sector == "real estate" and industry.startswith("reit"):
        return REIT_GROUP
    if sector == "utilities" and (industry.startswith("regulated") or industry == "diversified utilities"):
        return UTILITY_GROUP
    return None


def uses_equity_path(sector: str | None, ticker: str | None = None, industry: str | None = None) -> bool:
    """Eigenkapitalpfad (FCFE): Banken, Versicherer, Vermögensverwalter, Kreditgeber sowie REITs und regulierte Versorger."""
    bank = (sector or "").strip().lower() in FINANCIAL_SECTORS and not is_non_bank_financial(ticker, industry)
    return bank or dividend_group(sector, industry) is not None


def is_non_bank_financial(ticker: str | None, industry: str | None) -> bool:
    """Gehört das Unternehmen zu den Finanzdienstleistern, die im FCFF-Pfad bewertet werden (Modell 2.6.0)?"""
    return (ticker or "").upper() in NON_BANK_TICKERS or (industry or "").strip().lower() in NON_BANK_INDUSTRIES


def peer_group(sector: str | None, ticker: str | None = None, industry: str | None = None) -> str | None:
    """Vergleichsgruppe für Branchenmedian und Beta: der Sektor, bei Nicht-Banken ihre eigene Gruppe."""
    if sector and sector.strip().lower() in FINANCIAL_SECTORS and is_non_bank_financial(ticker, industry):
        return NON_BANK_GROUP
    return dividend_group(sector, industry) or sector


def classify(sector: str | None, revenue_growth: float | None, ebit: float | None, fcff: float | None,
             ticker: str | None = None, industry: str | None = None) -> str:
    """Sequenzielle Prüfung nach Abb. 4.1: erst Branche, dann Lebenszyklus."""
    if sector and sector.strip().lower() in FINANCIAL_SECTORS and not is_non_bank_financial(ticker, industry):
        return "Financial"
    if dividend_group(sector, industry):
        return "Dividend"
    if revenue_growth is None or ebit is None:
        return "Unclassified"
    if revenue_growth > 0.20 and ebit < 0:
        return "Young Growth"
    if revenue_growth > 0.10 and ebit > 0:
        return "Growth"
    if 0 <= revenue_growth <= 0.10 and fcff is not None and fcff > 0:
        return "Mature"
    if revenue_growth < 0:
        return "Declining"
    return "Unclassified"


# --------------------------------------------------------------------------- Hilfsfunktionen


def interpolate(start: float, target: float, year: int, years: int = FORECAST_YEARS) -> float:
    """Lineare Konvergenz (5.1): Jahr 0 = Startwert, Jahr 10 = Zielwert."""
    return start + (target - start) * year / years


def discount_factors(rate: float, rate_stable: float, glide: bool = False) -> list[float]:
    """Abzinsungsfaktoren für Jahr 1 bis FORECAST_YEARS. Ohne glide (WI-Projekt): (1 + Kapitalkosten) hoch Jahr.
    Mit glide (Modell 2.8.0, Damodaran): Die Kapitalkosten gelten bis Jahr COST_GLIDE_FROM unverändert und gleiten in den
    Jahren danach linear auf die der stabilen Phase; die Faktoren sind kumuliert (Produkt der Jahresfaktoren)."""
    if not glide:
        return [(1 + rate) ** year for year in range(1, FORECAST_YEARS + 1)]
    factors, factor = [], 1.0
    for year in range(1, FORECAST_YEARS + 1):
        step = max(0, year - COST_GLIDE_FROM) / (FORECAST_YEARS - COST_GLIDE_FROM)
        factor *= 1 + rate + (rate_stable - rate) * step
        factors.append(factor)
    return factors


def cap_start_growth(g_start: float, g_source: str, notes: list[str]) -> tuple[float, str]:
    """Startwachstum auf MAX_START_GROWTH begrenzen. Das Wachstum stammt aus einem einzigen Basisjahr; ein
    Ausreißerjahr (z. B. ungewöhnlich hohe Reinvestition) würde sonst den fairen Wert stark verzerren."""
    if g_start <= MAX_START_GROWTH:
        return g_start, g_source
    notes.append(f"Startwachstum {g_start:.1%} auf {MAX_START_GROWTH:.0%} begrenzt (Ausreißer im Basisjahr)")
    return MAX_START_GROWTH, f"{g_source}, begrenzt"


def floor_stable_growth(g_stable: float, notes: list[str]) -> float:
    """Dauerwachstum nicht unter MIN_STABLE_GROWTH. Ein negatives Startwachstum (z. B. Gewinneinbruch in einem
    Krisenjahr) würde sonst als ewiges Schrumpfen in den Terminal Value übernommen."""
    if g_stable >= MIN_STABLE_GROWTH:
        return g_stable
    notes.append(f"Dauerwachstum {g_stable:.1%} auf {MIN_STABLE_GROWTH:.0%} angehoben (kein ewiges Schrumpfen)")
    return MIN_STABLE_GROWTH


def effective_tax_rate(income_tax_expense: float, income_before_tax: float) -> tuple[float, str | None]:
    """Effektiver Steuersatz (3.3), auf 0–99 % begrenzt. Rückgabe: (Satz, Hinweis oder None)."""
    if income_before_tax <= 0:
        raise ValuationError("Ergebnis vor Steuern <= 0: Steuersatz nicht bestimmbar")
    rate = income_tax_expense / income_before_tax
    if 0 <= rate < 1:
        return rate, None
    return min(max(rate, 0.0), 0.99), f"Steuersatz {rate:.1%} unplausibel – auf 0–99 % begrenzt"


def marginal_tax_rate(year: int) -> float:
    """Gesetzlicher US-Körperschaftsteuersatz (Bund) im Jahr des Stichtags: 21 % seit 2018 (Tax Cuts and Jobs
    Act), davor 35 %. Damodaran: Auf Dauer nähert sich der effektive Satz dem gesetzlichen."""
    for since, rate in US_TAX_RATES:
        if year >= since:
            return rate
    return US_TAX_RATES[-1][1]


def research_asset(rd_by_year: list[float], life: int = RD_LIFE_YEARS) -> tuple[float, float]:
    """Forschung und Entwicklung kapitalisieren (Damodaran): F&E wird wie eine Investition behandelt und linear
    über `life` Jahre abgeschrieben. rd_by_year: F&E-Aufwand je Jahr, neuestes zuerst.
    Rückgabe: (Vermögenswert am Ende des neuesten Jahres, Abschreibung im neuesten Jahr).
    Das neueste Jahr ist noch nicht abgeschrieben; fehlende ältere Jahre zählen als 0."""
    asset = sum(rd * (life - age) / life for age, rd in enumerate(rd_by_year[:life]))
    amortization = sum(rd / life for rd in rd_by_year[1:life + 1])
    return asset, amortization


def free_cash_flow_to_firm(ebit: float, income_tax_expense: float, income_before_tax: float, capex: float,
                           depreciation_amortization: float, delta_working_capital: float,
                           rd_net: float = 0.0, loss_without_tax: bool = False) -> dict:
    """FCFF aus den Basisgrößen – die EINZIGE Stelle mit dieser Formel (Bewertung, Verlauf und Branche nutzen sie).
    capex und delta_working_capital mit Vorzeichen „Ausgabe/Zunahme = positiv“.
    rd_net = F&E-Aufwand − Abschreibung der kapitalisierten F&E: erhöht Gewinn und Reinvestition um denselben
    Betrag, der FCFF bleibt gleich (Damodaran). loss_without_tax: Verlustjahre mit Steuersatz 0 rechnen statt
    abzubrechen (nur für die Vorjahre der Normalisierung)."""
    if loss_without_tax and income_before_tax <= 0:
        tax_rate, tax_note = 0.0, None
    else:
        tax_rate, tax_note = effective_tax_rate(income_tax_expense, income_before_tax)
    after_tax_ebit = ebit * (1 - tax_rate)                                           # (3.3)
    reinvestment = capex - depreciation_amortization + delta_working_capital         # Tab. 5.2
    return {"tax_rate": tax_rate, "tax_note": tax_note, "after_tax_ebit": after_tax_ebit,
            "reinvestment": reinvestment, "fcff": after_tax_ebit - reinvestment,      # (3.6)
            "rd_net": rd_net, "after_tax_ebit_adjusted": after_tax_ebit + rd_net,
            "reinvestment_adjusted": reinvestment + rd_net}


def lease_interest(lease_liabilities: float, pre_tax_cost_of_debt: float) -> float:
    """Zinsanteil der Leasingraten (Damodaran): Leasingschulden zu Beginn des Jahres × Fremdkapitalzins vor Steuern.
    Die Leasingraten mindern das EBIT; ihr Zinsanteil ist aber eine Finanzierungsausgabe wie die Zinsen auf Kredite.
    Weil die Leasingschulden schon in den Schulden stehen, gehört der Zinsanteil zurück ins operative Ergebnis.
    Näherung: Der Zins der Leasingverträge ist nicht bekannt, angesetzt wird der Fremdkapitalzins aus dem Rating."""
    return max(lease_liabilities, 0.0) * pre_tax_cost_of_debt


def shareholder_payout(dividends_paid: float, net_share_repurchases: float) -> float:
    """FCFE = Dividenden + Netto-Aktienrückkäufe (3.7) – Rückkäufe nur, wenn sie die Neuemissionen übersteigen."""
    return dividends_paid + max(net_share_repurchases, 0.0)


def investment_signal(difference_percent: float) -> str:
    """Vierstufige Modellindikation (Tab. 6.3) – keine Anlageempfehlung."""
    if difference_percent >= SIGNAL_THRESHOLD:
        return "Kaufen – Sicherheitsmarge > 20 %"
    if difference_percent >= 0:
        return "Beobachten/Halten – leicht unterbewertet"
    if difference_percent >= -SIGNAL_THRESHOLD:
        return "Beobachten/Halten – leicht überbewertet"
    return "Nicht kaufen – deutlich überbewertet"


def terminal_value_without_growth(v: "Valuation") -> float:
    """Barwert des Terminal Value, wenn das Unternehmen nach Jahr 10 nicht mehr wächst.
    Ohne Wachstum ist keine Reinvestition nötig: ausgeschüttet wird der volle Gewinn
    (FCFF: EBIT nach Steuern, FCFE: Jahresüberschuss)."""
    last, c = v.projection[-1], v.computed
    earnings = (last.base * (c.get("ebit_margin_stable", c["ebit_margin"]) * (1 - c["tax_rate_stable"]) + c["rd_margin"]) if v.path == "FCFF"
                else last.base)
    return earnings / v.terminal["discount_rate"] / last.discount_factor


# --------------------------------------------------------------------------- Ergebnis


@dataclass(frozen=True)
class PastYear:
    """Ein Jahr für die Normalisierung des Basisjahres (Damodaran: nicht ein Ausnahmejahr bewerten, sondern ein
    normales). FCFF-Pfad: Gewinn = EBIT nach Steuern, Kapital = investiertes Kapital des Vorjahres (beide inkl.
    kapitalisierter F&E). FCFE-Pfad: Gewinn = Jahresüberschuss, Kapital = Eigenkapital des Vorjahres."""
    label: str
    earnings: float
    reinvestment: float
    capital: float
    lease: float = 0.0          # Modell 2.5.5: Leasingschulden zu Beginn des Jahres (Zinsanteil zurück zum Gewinn)


def cycle_base(years: list[PastYear] | None) -> tuple[float, float] | None:
    """Modell 2.5, zyklische Unternehmen: Reinvestitionsquote und Rendite eines normalen Jahres über den ganzen Zyklus,
    als Median der Jahreswerte über bis zu CYCLE_YEARS Jahre – wie die Marge (domain/cycle.py). Der Median statt der
    Summen, weil Krisen- und Abschreibungsjahre die Summe der Gewinne fast auf null drücken können: Bei United Airlines
    ergäben die Summen 2019–2024 eine Rendite von 1 % und eine Reinvestitionsquote von 629 %. Die Reinvestitionsquote
    zählt nur in Jahren mit Gewinn (bei Verlust ist sie nicht definiert). None bei weniger als 3 brauchbaren Jahren
    oder nicht positiver Rendite – dann gilt das einzelne Basisjahr."""
    years = (years or [])[:CYCLE_YEARS]
    returns = [y.earnings / y.capital for y in years if y.capital > 0]
    rates = [y.reinvestment / y.earnings for y in years if y.earnings > 0]
    if min(len(returns), len(rates)) < MIN_NORMALIZATION_YEARS or median(returns) <= 0:
        return None
    return median(rates), median(returns)


def normalized_base(years: list[PastYear] | None, count: int = NORMALIZATION_YEARS) -> tuple[float, float] | None:
    """Normalisierte Reinvestitionsquote und Rendite: Summen über die letzten NORMALIZATION_YEARS Jahre
    (Summe Reinvestition ÷ Summe Gewinn, Summe Gewinn ÷ Summe Kapital). Die Summen gewichten große Jahre stärker
    und vertragen einzelne Verlustjahre. Rückgabe None, wenn zu wenige Jahre vorliegen oder die Summen nicht
    positiv sind – dann gilt das einzelne Basisjahr."""
    years = (years or [])[:count]
    earnings, capital = sum(y.earnings for y in years), sum(y.capital for y in years)
    if len(years) < MIN_NORMALIZATION_YEARS or earnings <= 0 or capital <= 0:
        return None
    return sum(y.reinvestment for y in years) / earnings, earnings / capital


@dataclass
class ProjectionYear:
    """Eine Zeile der 10-Jahres-Projektion (Tab. 5.3 bzw. 5.8)."""
    year: int
    growth: float
    reinvestment_rate: float
    base: float                 # FCFF: Umsatz, FCFE: Jahresüberschuss
    cash_flow: float            # FCFF bzw. FCFE des Jahres
    discount_factor: float
    present_value: float
    tax_rate: float | None = None   # nur FCFF: Steuersatz des Jahres (läuft vom effektiven zum gesetzlichen)


@dataclass
class Valuation:
    ticker: str
    path: str                   # "FCFF" oder "FCFE"
    company_type: str
    computed: dict              # alle Zwischenergebnisse mit Namen
    projection: list[ProjectionYear]
    terminal: dict
    bridge: dict                # Überleitung vom Barwert zum Wert je Aktie
    intrinsic_value: float      # fairer Wert je Aktie
    market_price: float
    notes: list[str]

    @property
    def difference_percent(self) -> float:
        return self.intrinsic_value / self.market_price - 1

    @property
    def investment_signal(self) -> str:
        return investment_signal(self.difference_percent)


# --------------------------------------------------------------------------- FCFF-Pfad (Kap. 5.1)


@dataclass
class FcffInputs:
    """Rohdaten nach Tab. 5.1. CapEx positiv (Ausgabe), delta_working_capital positiv = Kapitalbindung."""
    ticker: str
    sector: str | None
    revenue: float
    revenue_prev: float
    ebit: float
    interest_expense: float | None
    interest_income: float | None
    income_tax_expense: float
    income_before_tax: float
    capex: float
    depreciation_amortization: float
    delta_working_capital: float
    equity_prev: float
    debt_prev: float
    cash_prev: float
    debt: float
    cash: float
    short_term_investments: float
    long_term_investments: float
    market_cap: float
    share_price: float
    diluted_shares: float
    beta: float
    risk_free_rate: float
    equity_risk_premium: float
    debt_ratio_stable: float    # FK-Quote der stabilen Phase, Branchenmedian (3.20)
    # --- Weiterentwicklung nach Damodaran (Modell 2.0). Ohne diese Angaben rechnet value_fcff wie im WI-Projekt.
    marginal_tax_rate: float | None = None      # gesetzlicher Steuersatz: Ziel in Jahr 10, Steuervorteil der Schulden
    rd_expense: float = 0.0                     # F&E-Aufwand des Basisjahres
    rd_amortization: float = 0.0                # Abschreibung der kapitalisierten F&E im Basisjahr
    rd_asset_prev: float = 0.0                  # kapitalisierte F&E ein Jahr zuvor (Teil des investierten Kapitals)
    rd_life: int = RD_LIFE_YEARS                # Nutzungsdauer der F&E in Jahren (nur zur Anzeige, je Branche)
    roc_cap_on_stable_wacc: bool = False        # Modell 2.2: stabile Rendite am WACC der stabilen Phase begrenzen
    sales_to_capital: float | None = None       # Modell 2.4: Umsatz ÷ Kapital der Branche, nur bei Kapital <= 0
    cycle_margin: float | None = None           # Modell 2.5: Zielmarge zyklischer Unternehmen (Median über 10 Jahre)
    return_floor: bool = False                  # Modell 2.5: stabile Rendite mindestens die Kapitalkosten (Damodaran)
    past_years: list[PastYear] | None = None    # Basisjahr und Vorjahre für die Normalisierung, neuestes zuerst
    lease_liabilities: float = 0.0              # Modell 2.5.5: Leasingschulden ein Jahr zuvor (in `debt` enthalten)
    minority_interest: float = 0.0              # Modell 2.5.5: Minderheitsanteile (letztes Quartal)
    preferred_stock: float = 0.0                # Modell 2.5.5: Vorzugsaktien (letztes Quartal)
    cap_reinvestment: bool = False              # Modell 2.6.0: Reinvestitionsquote folgt dem gedeckelten Wachstum
    industry: str | None = None                 # Modell 2.6.0: nur für den Unternehmenstyp (Nicht-Banken)
    growth_model: bool = False                  # Modell 2.7.0: Umsatzmethode für Wachstumsunternehmen zulassen
    revenue_cagr: float | None = None           # Modell 2.7.0: nachhaltiges Umsatzwachstum p. a. (Minimum aus 3 und 5 Jahren)
    target_margin: float | None = None          # Modell 2.7.0: EBIT-Marge der Branche (Median der Vergleichsunternehmen)
    growth_sales_to_capital: float | None = None   # Modell 2.7.0: Umsatz ÷ Kapital der Branche (Sektor als Ersatz)
    stable_growth_is_rf: bool = False           # Modell 2.8.0: Dauerwachstum = risikoloser Zins (Damodaran-Standard)
    glide_cost_of_capital: bool = False         # Modell 2.8.0: Kapitalkosten gleiten in Jahr 6 bis 10 auf die stabilen
    mk_expense: float = 0.0                     # Modell 2.8.0: Marketingaufwand des Basisjahres (nur wo getrennt ausgewiesen)
    mk_amortization: float = 0.0                # Abschreibung des kapitalisierten Marketings im Basisjahr
    mk_asset_prev: float = 0.0                  # kapitalisiertes Marketing ein Jahr zuvor (Teil des investierten Kapitals)
    mk_life: int = MARKETING_LIFE_YEARS         # Nutzungsdauer des Marketings in Jahren (nur zur Anzeige)


def value_fcff(x: FcffInputs, rating_table: list[RatingClass], wacc_shift: float = 0.0,
               g_stable_override: float | None = None) -> Valuation:
    """wacc_shift / g_stable_override: nur für Szenarien (Sensitivität), sonst Standardwerte."""
    notes = []

    # --- Plausibilitätsprüfungen: lieber abbrechen als eine sinnlose Zahl liefern (Kap. 6.2.3)
    # Modell 2.5: Mit normalisierter Marge (zyklisch oder vorübergehender Verlust) ist ein Verlustjahr kein Abbruchgrund.
    # Wie bei Damodaran zahlt das Unternehmen im Verlustjahr keine Steuern; der Satz steigt in der Projektion auf den
    # gesetzlichen (Annäherung an den Verlustvortrag).
    normalized_margin = x.cycle_margin is not None
    growth_mode = (x.growth_model and x.revenue_cagr is not None and x.revenue_cagr > GROWTH_TRIGGER
                   and x.target_margin is not None and bool(x.growth_sales_to_capital) and x.revenue > 0)
    normalized_margin = normalized_margin or growth_mode   # Verlustjahre zählen mit Steuersatz 0 (Wachstumsunternehmen)
    if x.income_before_tax <= 0 and not normalized_margin:
        raise ValuationError("Ergebnis vor Steuern <= 0: Steuersatz nicht bestimmbar")
    if x.diluted_shares <= 0 or x.share_price <= 0:
        raise ValuationError("Aktienanzahl oder Kurs fehlt")

    # --- Rating vorab: der Fremdkapitalzins wird schon für den Zinsanteil des Leasings gebraucht (Modell 2.5.5).
    # Die Zinsdeckung bleibt beim ausgewiesenen EBIT und Zinsaufwand – beide ohne Leasingzinsen.
    icr, icr_note = interest_coverage(x.ebit, x.interest_expense, x.interest_income)
    rating, spread, rating_note = synthetic_rating(icr, rating_table)
    # Zins für das Leasing: aus diesem Rating. Bei normalisierter Marge aus der Zinsdeckung mit dem normalen EBIT –
    # sonst ergäbe ein Verlustjahr die schlechteste Bonität und einen Leasingzins von rund 20 %.
    lease_spread = spread
    if x.cycle_margin is not None and x.lease_liabilities > 0:
        lease_spread = synthetic_rating(interest_coverage(x.cycle_margin * x.revenue, x.interest_expense,
                                                          x.interest_income)[0], rating_table)[1]
    pre_tax_cost_of_debt = x.risk_free_rate + lease_spread
    lease = lease_interest(x.lease_liabilities, pre_tax_cost_of_debt)
    ebit = x.ebit + lease                               # EBIT ohne den Zinsanteil der Leasingraten (Damodaran)

    # --- 1. Kennzahlen des Basisjahres (Tab. 7.2)
    rd_net = x.rd_expense - x.rd_amortization            # Netto-Investition in Forschung (0 ohne F&E-Angaben)
    mk_net = x.mk_expense - x.mk_amortization            # Modell 2.8.0: Netto-Investition in Marketing (0 ohne Angaben)
    intangible_net = rd_net + mk_net                     # beides wirkt wie die Forschung auf Gewinn und Reinvestition
    base = free_cash_flow_to_firm(ebit, x.income_tax_expense, x.income_before_tax, x.capex,
                                  x.depreciation_amortization, x.delta_working_capital, intangible_net,
                                  loss_without_tax=normalized_margin)
    tax_rate, after_tax_ebit = base["tax_rate"], base["after_tax_ebit"]           # (3.3)
    if base["tax_note"]:
        notes.append(base["tax_note"])
    after_tax_ebit_adjusted = base["after_tax_ebit_adjusted"]                      # inkl. kapitalisierter F&E
    invested_capital = (x.equity_prev + x.debt_prev - x.cash_prev + x.rd_asset_prev  # (3.5) + Forschungsvermögen
                        + x.mk_asset_prev)                                           # + Marketingvermögen (2.8.0)
    if after_tax_ebit_adjusted <= 0 and not normalized_margin:
        raise ValuationError("EBIT nach Steuern <= 0: FCFF-Modell nicht anwendbar")
    # Modell 2.4: Ist das Kapital in der Bilanz <= 0 (z. B. durch Aktienrückkäufe), sagt Gewinn ÷ Kapital nichts aus.
    # Dann Kapitalrendite = eigene Marge × Umsatz ÷ Kapital der Branche (Damodaran: Sales to Capital).
    capital_from_industry = invested_capital <= 0
    if capital_from_industry:
        sales_to_capital = x.sales_to_capital or (x.growth_sales_to_capital if growth_mode else None)
        if not sales_to_capital:
            raise ValuationError("Investiertes Kapital <= 0 und keine Branche mit mindestens 5 Vergleichs"
                                 "unternehmen für Umsatz ÷ Kapital: FCFF-Modell nicht anwendbar")
        roc_base = after_tax_ebit_adjusted / x.revenue * sales_to_capital
        notes.append(f"Kapital in der Bilanz <= 0 – Kapitalrendite aus eigener Marge "
                     f"({after_tax_ebit_adjusted / x.revenue:.1%}) × Umsatz ÷ Kapital der Branche "
                     f"({sales_to_capital:.2f}) = {roc_base:.1%}")
    else:
        roc_base = after_tax_ebit_adjusted / invested_capital                       # (3.1)
    reinvestment = base["reinvestment"]                                             # Tab. 5.2
    reinvestment_rate_base = (base["reinvestment_adjusted"] / after_tax_ebit_adjusted   # (3.4)
                              if after_tax_ebit_adjusted > 0 else None)                 # Verlustjahr: nicht definiert
    fcff = base["fcff"]                                                             # (3.6)

    # --- 2. Wachstum (Kap. 3.2). Mit Vorjahren: normalisiert (Damodaran). Ohne: Basisjahr, sonst historisch (WI).
    g_historical = x.revenue / x.revenue_prev - 1 if x.revenue_prev else None
    past_years = x.past_years
    if past_years and any(y.lease for y in past_years):   # Modell 2.5.5: Zinsanteil des Leasings auch in den Vorjahren
        tax = x.marginal_tax_rate if x.marginal_tax_rate is not None else tax_rate  # Steuer auf den Zinsanteil
        past_years = [replace(y, earnings=y.earnings + lease_interest(y.lease, pre_tax_cost_of_debt) * (1 - tax))
                      for y in past_years]
    # Zyklische Unternehmen (Modell 2.5): ein normales Jahr über den ganzen Zyklus (Median über 10 Jahre), sonst
    # Summen über 5 Jahre. Fünf Jahre können genau eine Krise enthalten (Airlines 2020/21) und kein ganzer Zyklus sein.
    span = CYCLE_YEARS if x.cycle_margin is not None else NORMALIZATION_YEARS
    normalized = cycle_base(past_years) if x.cycle_margin is not None else normalized_base(past_years)
    if capital_from_industry:                         # Kapital der Vorjahre ebenfalls unbrauchbar: nur die Quote
        years = (past_years or [])[:span]
        earnings = sum(y.earnings for y in years)
        normalized = ((sum(y.reinvestment for y in years) / earnings, roc_base)
                      if len(years) >= MIN_NORMALIZATION_YEARS and earnings > 0 and roc_base > 0 else None)
    if not normalized and after_tax_ebit_adjusted <= 0 and not growth_mode:   # Verlustjahr ohne Vorjahre: nicht bewertbar
        raise ValuationError("EBIT nach Steuern <= 0 und keine normalisierbaren Vorjahre: FCFF-Modell nicht anwendbar")
    if growth_mode:                                   # Modell 2.7.0: Wachstum aus dem Umsatz, nicht aus Reinvestition × Rendite
        reinvestment_rate, roc, years_used = (reinvestment_rate_base or 0.0), roc_base, 0
        g_fundamental = reinvestment_rate * roc
        g_start = min(x.revenue_cagr, GROWTH_START_CAP)
        g_source = (f"Nachhaltiges Umsatzwachstum (Minimum aus 3 und 5 Jahren, {x.revenue_cagr:.1%})"
                    + (", begrenzt" if x.revenue_cagr > GROWTH_START_CAP else ""))
    elif normalized:
        reinvestment_rate, roc = normalized
        years_used = min(len(past_years), span)
        g_fundamental = reinvestment_rate * roc                                     # (3.2)
        g_start, g_source = g_fundamental, f"fundamental, normalisiert über {years_used} Jahre"
    else:
        reinvestment_rate, roc, years_used = reinvestment_rate_base, roc_base, 0
        g_fundamental = reinvestment_rate * roc                                     # (3.2)
        if g_fundamental > 0:
            g_start, g_source = g_fundamental, "fundamental"
        elif g_historical is not None:
            g_start, g_source = g_historical, "historisches Umsatzwachstum"
        else:
            raise ValuationError("Weder fundamentales noch historisches Wachstum bestimmbar")
    if not growth_mode:
        g_before_cap = g_start
        g_start, g_source = cap_start_growth(g_start, g_source, notes)
        if x.cap_reinvestment and g_start < g_before_cap and g_source.startswith("fundamental") and roc > 0:
            # Modell 2.6.0: Wachstum, Reinvestition und Rendite müssen zusammenpassen (Damodaran): Wer nur 15 % wächst,
            # investiert nur so viel, wie diese 15 % bei der gegebenen Rendite brauchen.
            reinvestment_rate = g_start / roc
            notes.append(f"Reinvestitionsquote auf {reinvestment_rate:.1%} gesenkt "
                         f"(Wachstum {g_start:.0%} ÷ Rendite {roc:.1%})")

    # --- 3. Kapitalkosten (Kap. 3.3)
    cost_of_equity = x.risk_free_rate + x.beta * x.equity_risk_premium              # (3.12) CAPM
    notes += [n for n in (icr_note, rating_note) if n]
    # Steuersatz der stabilen Phase: gesetzlicher Satz, wenn angegeben – sonst bleibt es beim effektiven (WI)
    tax_rate_stable = x.marginal_tax_rate if x.marginal_tax_rate is not None else tax_rate
    cost_of_debt = (x.risk_free_rate + spread) * (1 - tax_rate_stable)              # (3.13)
    equity_weight = x.market_cap / (x.market_cap + x.debt)                          # (3.15)
    debt_weight = 1 - equity_weight                                                 # (3.16)
    wacc = equity_weight * cost_of_equity + debt_weight * cost_of_debt + wacc_shift # (2.4)

    # --- 4. Stabile Phase (Kap. 3.4)
    g_stable = floor_stable_growth(x.risk_free_rate if x.stable_growth_is_rf        # (3.18) Modell 2.8.0: Zins
                                   else min(x.risk_free_rate, g_start), notes)      # WI: höchstens das Startwachstum
    if g_stable_override is not None:
        g_stable = g_stable_override
    cost_of_equity_stable = x.risk_free_rate + BETA_STABLE * x.equity_risk_premium
    wacc_stable = (1 - x.debt_ratio_stable) * cost_of_equity_stable + x.debt_ratio_stable * cost_of_debt + wacc_shift
    # Überrendite der stabilen Phase: gemessen an den Kapitalkosten, mit denen der Terminal Value abgezinst wird
    # (WI 9.5.6, wie im FCFE-Pfad). Ohne den Schalter wie im WI-Projekt am heutigen WACC (3.17).
    roc_cap_base = wacc_stable if x.roc_cap_on_stable_wacc else wacc
    roc_stable = min(roc, roc_cap_base + EXCESS_RETURN_CAP)                         # (3.17)
    if x.return_floor and roc_stable < wacc_stable:   # Modell 2.5 (Damodaran): auf Dauer mindestens die Kapitalkosten
        notes.append(f"Stabile Kapitalrendite von {roc_stable:.1%} auf die Kapitalkosten der stabilen Phase "
                     f"({wacc_stable:.1%}) angehoben")
        roc_stable = wacc_stable
    reinvestment_rate_stable = g_stable / roc_stable if roc_stable else 0.0         # (3.19)
    if wacc_stable <= g_stable:
        raise ValuationError("WACC der stabilen Phase <= stabiles Wachstum: Terminal Value nicht definiert")

    company_type = classify(x.sector, g_historical, ebit, fcff, x.ticker, x.industry)
    if growth_mode:
        company_type = "Growth" if ebit > 0 else "Young Growth"
    elif company_type not in ("Mature", "Financial"):
        notes.append(f"Typ {company_type}: Standardparametrisierung verwendet (WI Kap. 4)")

    # --- 5. Projektion über 10 Jahre (Tab. 5.3)
    factors = discount_factors(wacc, wacc_stable, x.glide_cost_of_capital)          # Modell 2.8.0: optional gleitend
    margin = ebit / x.revenue
    # Modell 2.5: Zielmarge über den Zyklus. Die Margen der Vorjahre stammen aus dem ausgewiesenen EBIT; der Zinsanteil
    # des Leasings wird mit dem heutigen Anteil am Umsatz ergänzt (vor 2019 standen Operating Leases nicht in der Bilanz).
    cycle_margin = x.cycle_margin + lease / x.revenue if x.cycle_margin is not None else None
    margin_stable = cycle_margin if cycle_margin is not None else margin
    rd_margin = intangible_net / x.revenue               # Netto-Investition in Forschung (und Marketing) je Dollar Umsatz
    revenue = x.revenue
    projection = []
    target_margin = roc_imputed = None
    if growth_mode:
        # Modell 2.7.0: Umsatzmethode. Das Kapital wächst mit der Reinvestition; die Kapitalrendite in Jahr 10 ergibt sich daraus.
        target_margin = max(x.target_margin, margin)                # nie unter die heutige Marge
        capital = invested_capital if invested_capital > 0 else x.revenue / x.growth_sales_to_capital
        margin_stable = target_margin
        for year in range(1, FORECAST_YEARS + 1):
            growth = (g_start if year <= GROWTH_HIGH_YEARS
                      else g_start + (g_stable - g_start) * (year - GROWTH_HIGH_YEARS) / (FORECAST_YEARS - GROWTH_HIGH_YEARS))
            margin_year = margin + (target_margin - margin) * min(year, GROWTH_MARGIN_YEARS) / GROWTH_MARGIN_YEARS
            tax_year = interpolate(tax_rate, tax_rate_stable, year)
            if margin_year <= 0:
                tax_year = 0.0                                       # kein Gewinn, keine Steuer (kein Verlustvortrag)
            previous, revenue = revenue, revenue * (1 + growth)
            earnings = revenue * (margin_year * (1 - tax_year) + rd_margin)
            reinvestment_year = (revenue - previous) / x.growth_sales_to_capital
            fcff_year = earnings - reinvestment_year
            if year == FORECAST_YEARS:
                roc_imputed = earnings / capital if capital > 0 else None
            capital += reinvestment_year
            rr = reinvestment_year / earnings if earnings > 0 else 0.0
            factor = factors[year - 1]
            projection.append(ProjectionYear(year, growth, rr, revenue, fcff_year, factor, fcff_year / factor, tax_year))
        roc_stable = max(min(roc_imputed if roc_imputed is not None else wacc_stable, wacc_stable + EXCESS_RETURN_CAP),
                         wacc_stable)
        reinvestment_rate_stable = g_stable / roc_stable
        notes.append(f"Wachstumsunternehmen (Modell 2.7.0): Umsatzwachstum {g_start:.1%} für {GROWTH_HIGH_YEARS} Jahre, "
                     f"Marge {margin:.1%} → {target_margin:.1%} in {GROWTH_MARGIN_YEARS} Jahren, Umsatz ÷ Kapital "
                     f"{x.growth_sales_to_capital:.2f}, Kapitalrendite in Jahr 10 {roc_imputed:.1%}"
                     if roc_imputed is not None else "Wachstumsunternehmen (Modell 2.7.0)")
    for year in range(1, 1 if growth_mode else FORECAST_YEARS + 1):
        growth = interpolate(g_start, g_stable, year)
        rr = interpolate(reinvestment_rate, reinvestment_rate_stable, year)
        tax_year = interpolate(tax_rate, tax_rate_stable, year)                    # effektiv -> gesetzlich
        revenue = revenue * (1 + growth)
        margin_year = margin_path(margin, cycle_margin, year)                    # zyklisch: Weg zur Zielmarge
        fcff_year = revenue * (margin_year * (1 - tax_year) + rd_margin) * (1 - rr)
        factor = factors[year - 1]
        projection.append(ProjectionYear(year, growth, rr, revenue, fcff_year, factor, fcff_year / factor, tax_year))

    # --- 6. Terminal Value (Tab. 5.4)
    after_tax_ebit_11 = projection[-1].base * (margin_stable * (1 - tax_rate_stable) + rd_margin) * (1 + g_stable)
    fcff_11 = after_tax_ebit_11 * (1 - reinvestment_rate_stable)
    terminal_value = fcff_11 / (wacc_stable - g_stable)                             # (3.24)
    pv_terminal = terminal_value / factors[-1]                                      # Faktor des Jahres 10

    # --- 7. Vom Unternehmenswert zum Wert je Aktie
    pv_cash_flows = sum(p.present_value for p in projection)
    enterprise_value = pv_cash_flows + pv_terminal                                  # (3.25)
    non_operating_assets = x.cash + x.short_term_investments + x.long_term_investments
    claims = x.minority_interest + x.preferred_stock   # Modell 2.5.5: gehört nicht den Stammaktionären (Damodaran)
    equity_value = enterprise_value + non_operating_assets - x.debt - claims        # (3.26)
    if equity_value <= 0:                             # Modell 2.8.3: eine Aktie ist nie weniger als 0 wert (Damodaran)
        notes.append(NEGATIVE_EQUITY)
    value_per_share = max(equity_value, 0.0) / x.diluted_shares                     # (3.27)

    computed = {
        "tax_rate": tax_rate, "invested_capital": invested_capital, "after_tax_ebit": after_tax_ebit,
        "sales_to_capital": x.sales_to_capital if capital_from_industry else None,
        "roc": roc, "reinvestment": reinvestment, "reinvestment_rate": reinvestment_rate, "fcff": fcff,
        "g_fundamental": g_fundamental, "g_historical": g_historical, "g_start": g_start, "g_source": g_source,
        "cost_of_equity": cost_of_equity, "icr": icr, "rating": rating, "default_spread": spread,
        "cost_of_debt": cost_of_debt, "equity_weight": equity_weight, "debt_weight": debt_weight, "wacc": wacc,
        "g_stable": g_stable, "roc_stable": roc_stable, "reinvestment_rate_stable": reinvestment_rate_stable,
        "cost_of_equity_stable": cost_of_equity_stable, "debt_ratio_stable": x.debt_ratio_stable,
        "wacc_stable": wacc_stable, "ebit_margin": margin, "ebit_margin_stable": margin_stable,
        "cycle_margin": cycle_margin, "lease_interest": lease, "lease_rate": pre_tax_cost_of_debt,
        "ebit_adjusted": ebit,
        # Weiterentwicklung: roc / reinvestment_rate oben sind die VERWENDETEN Werte (normalisiert, falls möglich)
        "roc_base": roc_base, "reinvestment_rate_base": reinvestment_rate_base, "normalized_years": years_used,
        "rd_net": rd_net, "rd_margin": rd_margin, "after_tax_ebit_adjusted": after_tax_ebit_adjusted,
        "mk_net": mk_net, "intangible_net": intangible_net, "glide": x.glide_cost_of_capital,
        "reinvestment_adjusted": base["reinvestment_adjusted"], "tax_rate_stable": tax_rate_stable,
        # Modell 2.7.0: Umsatzmethode für Wachstumsunternehmen
        "growth_model": growth_mode, "revenue_cagr": x.revenue_cagr, "target_margin": target_margin,
        "growth_sales_to_capital": x.growth_sales_to_capital if growth_mode else None, "roc_imputed": roc_imputed,
    }
    terminal = {"cash_flow_next": fcff_11, "discount_rate": wacc_stable, "growth": g_stable,
                "terminal_value": terminal_value, "present_value": pv_terminal,
                "share_of_value": pv_terminal / enterprise_value if enterprise_value > 0 else None}
    bridge = {"pv_cash_flows": pv_cash_flows, "pv_terminal": pv_terminal, "enterprise_value": enterprise_value,
              "non_operating_assets": non_operating_assets, "debt": x.debt,
              "minority_interest": x.minority_interest, "preferred_stock": x.preferred_stock, "equity_value": equity_value,
              "diluted_shares": x.diluted_shares, "value_per_share": value_per_share}
    return Valuation(x.ticker, "FCFF", company_type, computed, projection, terminal, bridge,
                     value_per_share, x.share_price, notes)



# --------------------------------------------------------------------------- FCFE-Pfad (Kap. 5.2)


@dataclass
class FcfeInputs:
    """Rohdaten nach Tab. 5.6. Dividenden und Netto-Aktienrückkäufe als positive Beträge (Abflüsse)."""
    ticker: str
    sector: str | None
    net_income: float
    net_income_prev: float
    equity_prev: float
    dividends_paid: float
    net_share_repurchases: float
    share_price: float
    diluted_shares: float
    beta: float
    risk_free_rate: float
    equity_risk_premium: float
    past_years: list[PastYear] | None = None    # Modell 2.0: Basisjahr und Vorjahre für die Normalisierung
    return_floor: bool = False                  # Modell 2.5: stabile Rendite mindestens die Eigenkapitalkosten
    cap_reinvestment: bool = False              # Modell 2.6.0: Reinvestitionsquote folgt dem gedeckelten Wachstum
    company_type: str = "Financial"             # Modell 2.7.0: "Dividend" für REITs und regulierte Versorger
    normalize_loss: bool = False                # Modell 2.7.1: Verlustjahr -> durchschnittlicher Gewinn der Vorjahre
    stable_growth_is_rf: bool = False           # Modell 2.8.0: Dauerwachstum = risikoloser Zins
    glide_cost_of_capital: bool = False         # Modell 2.8.0: Eigenkapitalkosten gleiten in Jahr 6 bis 10 auf die stabilen


def value_fcfe(x: FcfeInputs, wacc_shift: float = 0.0, g_stable_override: float | None = None) -> Valuation:
    """wacc_shift verschiebt hier die Eigenkapitalkosten (FCFE wird mit ihnen abgezinst)."""
    notes = []
    if x.net_income <= 0 and x.normalize_loss:
        # Modell 2.7.1 (Damodaran: normalisierter Gewinn): Ein Verlustjahr ersetzt der durchschnittliche Jahresüberschuss
        # der letzten Jahre, wenn dieser positiv ist.
        years = (x.past_years or [])[:NORMALIZATION_YEARS]
        average = sum(y.earnings for y in years) / len(years) if years else 0.0
        if len(years) >= MIN_NORMALIZATION_YEARS and average > 0:
            notes.append(f"Verlust im Basisjahr ({x.net_income:,.0f}) – Durchschnitt der letzten {len(years)} Jahre "
                         f"({average:,.0f}) als Gewinn angesetzt")
            x = replace(x, net_income=average)
    if x.net_income <= 0:
        raise ValuationError("Jahresüberschuss <= 0: FCFE-Projektion nicht sinnvoll")
    if x.equity_prev <= 0:
        raise ValuationError("Eigenkapital des Vorjahres <= 0: ROE nicht bestimmbar")
    if x.diluted_shares <= 0 or x.share_price <= 0:
        raise ValuationError("Aktienanzahl oder Kurs fehlt")

    # --- 1. Kennzahlen des Basisjahres (Tab. 8.2)
    roe_base = x.net_income / x.equity_prev                                         # (3.8)
    payout = shareholder_payout(x.dividends_paid, x.net_share_repurchases)          # Dividenden + Rückkäufe
    equity_reinvestment = x.net_income - payout                                     # (3.9)
    equity_reinvestment_rate_base = equity_reinvestment / x.net_income              # (3.10)
    fcfe = x.net_income - equity_reinvestment                                       # (3.7)
    payout_ratio = x.dividends_paid / x.net_income                                  # (3.11)

    # --- 2. Wachstum. Mit Vorjahren: normalisiert (Damodaran). Ohne: Basisjahr, sonst historisch (WI).
    g_historical = x.net_income / x.net_income_prev - 1 if x.net_income_prev > 0 else None
    normalized = normalized_base(x.past_years)
    if normalized:
        equity_reinvestment_rate, roe = normalized
        years_used = min(len(x.past_years), NORMALIZATION_YEARS)
        g_fundamental = equity_reinvestment_rate * roe
        g_start, g_source = g_fundamental, f"fundamental, normalisiert über {years_used} Jahre"
    else:
        equity_reinvestment_rate, roe, years_used = equity_reinvestment_rate_base, roe_base, 0
        g_fundamental = equity_reinvestment_rate * roe
        if g_fundamental > 0:
            g_start, g_source = g_fundamental, "fundamental"
        elif g_historical is not None:
            g_start, g_source = g_historical, "historisches Gewinnwachstum"
        else:
            raise ValuationError("Weder fundamentales noch historisches Wachstum bestimmbar")
    g_before_cap = g_start
    g_start, g_source = cap_start_growth(g_start, g_source, notes)
    if x.cap_reinvestment and g_start < g_before_cap and g_source.startswith("fundamental") and roe > 0:
        equity_reinvestment_rate = g_start / roe                                    # Modell 2.6.0, wie im FCFF-Pfad
        notes.append(f"Reinvestitionsquote auf {equity_reinvestment_rate:.1%} gesenkt "
                     f"(Wachstum {g_start:.0%} ÷ Rendite {roe:.1%})")

    # --- 3. Eigenkapitalkosten und stabile Phase
    cost_of_equity = x.risk_free_rate + x.beta * x.equity_risk_premium + wacc_shift # (3.12)
    g_stable = floor_stable_growth(x.risk_free_rate if x.stable_growth_is_rf else min(x.risk_free_rate, g_start), notes)
    if g_stable_override is not None:
        g_stable = g_stable_override
    cost_of_equity_stable = x.risk_free_rate + BETA_STABLE * x.equity_risk_premium + wacc_shift
    roe_stable = min(roe, cost_of_equity_stable + EXCESS_RETURN_CAP)                # (3.22)
    if x.return_floor and roe_stable < cost_of_equity_stable:   # Modell 2.5 (Damodaran): mindestens die EK-Kosten
        notes.append(f"Stabile Eigenkapitalrendite von {roe_stable:.1%} auf die Eigenkapitalkosten der stabilen Phase "
                     f"({cost_of_equity_stable:.1%}) angehoben")
        roe_stable = cost_of_equity_stable
    equity_reinvestment_rate_stable = g_stable / roe_stable                         # (3.23)
    if cost_of_equity_stable <= g_stable:
        raise ValuationError("Eigenkapitalkosten der stabilen Phase <= stabiles Wachstum")

    # --- 4. Projektion über 10 Jahre (Tab. 5.8)
    net_income = x.net_income
    factors = discount_factors(cost_of_equity, cost_of_equity_stable, x.glide_cost_of_capital)   # Modell 2.8.0
    projection = []
    for year in range(1, FORECAST_YEARS + 1):
        growth = interpolate(g_start, g_stable, year)
        rr = interpolate(equity_reinvestment_rate, equity_reinvestment_rate_stable, year)
        net_income = net_income * (1 + growth)
        fcfe_year = net_income * (1 - rr)
        factor = factors[year - 1]
        projection.append(ProjectionYear(year, growth, rr, net_income, fcfe_year, factor, fcfe_year / factor))

    # --- 5. Terminal Value (Tab. 5.9) und Wert je Aktie
    fcfe_11 = projection[-1].base * (1 + g_stable) * (1 - equity_reinvestment_rate_stable)
    terminal_value = fcfe_11 / (cost_of_equity_stable - g_stable)
    pv_terminal = terminal_value / factors[-1]
    pv_cash_flows = sum(p.present_value for p in projection)
    equity_value = pv_cash_flows + pv_terminal          # FCFE führt direkt zum Eigenkapitalwert
    if equity_value <= 0:                             # Modell 2.8.3: eine Aktie ist nie weniger als 0 wert (Damodaran)
        notes.append(NEGATIVE_EQUITY)
    value_per_share = max(equity_value, 0.0) / x.diluted_shares

    computed = {
        "roe": roe, "shareholder_payout": payout, "equity_reinvestment": equity_reinvestment,
        "equity_reinvestment_rate": equity_reinvestment_rate, "fcfe": fcfe, "payout_ratio": payout_ratio,
        "g_fundamental": g_fundamental, "g_historical": g_historical, "g_start": g_start, "g_source": g_source,
        "cost_of_equity": cost_of_equity, "g_stable": g_stable, "cost_of_equity_stable": cost_of_equity_stable,
        "roe_stable": roe_stable, "equity_reinvestment_rate_stable": equity_reinvestment_rate_stable,
        # Weiterentwicklung: roe / equity_reinvestment_rate oben sind die VERWENDETEN Werte (normalisiert)
        "roe_base": roe_base, "equity_reinvestment_rate_base": equity_reinvestment_rate_base,
        "normalized_years": years_used, "glide": x.glide_cost_of_capital,
    }
    terminal = {"cash_flow_next": fcfe_11, "discount_rate": cost_of_equity_stable, "growth": g_stable,
                "terminal_value": terminal_value, "present_value": pv_terminal,
                "share_of_value": pv_terminal / equity_value if equity_value > 0 else None}
    bridge = {"pv_cash_flows": pv_cash_flows, "pv_terminal": pv_terminal, "equity_value": equity_value,
              "diluted_shares": x.diluted_shares, "value_per_share": value_per_share}
    return Valuation(x.ticker, "FCFE", x.company_type, computed, projection, terminal, bridge,
                     value_per_share, x.share_price, notes)