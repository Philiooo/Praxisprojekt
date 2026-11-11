"""DCF-Bewertung nach Damodaran – Rechenweg aus dem WI-Projekt, Kapitel 3–5.

Reine Rechenlogik ohne Datenbank. Zinssätze und Quoten als Dezimalzahl (4,02 % = 0.0402).
Formelnummern in den Kommentaren beziehen sich auf das WI-Projekt.
"""

from dataclasses import dataclass

FORECAST_YEARS = 10           # Prognosezeitraum, Kap. 5.1.3
EXCESS_RETURN_CAP = 0.05      # stabile Rendite höchstens Kapitalkosten + 5 Prozentpunkte (3.17, 3.22)
BETA_STABLE = 1.0             # Beta in der stabilen Phase, Kap. 3.4
SIGNAL_THRESHOLD = 0.20       # Grenze der vierstufigen Indikation, Tab. 6.3
REPORT_DELAY_DAYS = 45        # Quartalszahlen gelten erst 45 Tage nach Quartalsende als veröffentlicht
MAX_START_GROWTH = 0.15       # Obergrenze für das Startwachstum (einzelne Ausreißerjahre dämpfen)
MIN_STABLE_GROWTH = 0.0       # Untergrenze für das Dauerwachstum: kein Schrumpfen bis in alle Ewigkeit
MODEL_VERSION = "1.3.0"       # bei jeder Änderung an Formeln oder Parametern erhöhen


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


def classify(sector: str | None, revenue_growth: float | None, ebit: float | None, fcff: float | None) -> str:
    """Sequenzielle Prüfung nach Abb. 4.1: erst Branche, dann Lebenszyklus."""
    if sector and sector.strip().lower() in FINANCIAL_SECTORS:
        return "Financial"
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


def free_cash_flow_to_firm(ebit: float, income_tax_expense: float, income_before_tax: float, capex: float,
                           depreciation_amortization: float, delta_working_capital: float) -> dict:
    """FCFF aus den Basisgrößen – die EINZIGE Stelle mit dieser Formel (Bewertung, Verlauf und Branche nutzen sie).
    capex und delta_working_capital mit Vorzeichen „Ausgabe/Zunahme = positiv“."""
    tax_rate, tax_note = effective_tax_rate(income_tax_expense, income_before_tax)
    after_tax_ebit = ebit * (1 - tax_rate)                                           # (3.3)
    reinvestment = capex - depreciation_amortization + delta_working_capital         # Tab. 5.2
    return {"tax_rate": tax_rate, "tax_note": tax_note, "after_tax_ebit": after_tax_ebit,
            "reinvestment": reinvestment, "fcff": after_tax_ebit - reinvestment}      # (3.6)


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
    earnings = last.base * c["ebit_margin"] * (1 - c["tax_rate"]) if v.path == "FCFF" else last.base
    return earnings / v.terminal["discount_rate"] / last.discount_factor


# --------------------------------------------------------------------------- Ergebnis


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


def value_fcff(x: FcffInputs, rating_table: list[RatingClass], wacc_shift: float = 0.0,
               g_stable_override: float | None = None) -> Valuation:
    """wacc_shift / g_stable_override: nur für Szenarien (Sensitivität), sonst Standardwerte."""
    notes = []

    # --- Plausibilitätsprüfungen: lieber abbrechen als eine sinnlose Zahl liefern (Kap. 6.2.3)
    if x.income_before_tax <= 0:
        raise ValuationError("Ergebnis vor Steuern <= 0: Steuersatz nicht bestimmbar")
    if x.diluted_shares <= 0 or x.share_price <= 0:
        raise ValuationError("Aktienanzahl oder Kurs fehlt")

    # --- 1. Kennzahlen des Basisjahres (Tab. 7.2)
    base = free_cash_flow_to_firm(x.ebit, x.income_tax_expense, x.income_before_tax, x.capex,
                                  x.depreciation_amortization, x.delta_working_capital)
    tax_rate, after_tax_ebit = base["tax_rate"], base["after_tax_ebit"]           # (3.3)
    if base["tax_note"]:
        notes.append(base["tax_note"])
    invested_capital = x.equity_prev + x.debt_prev - x.cash_prev                   # (3.5)
    if invested_capital <= 0 or after_tax_ebit <= 0:
        raise ValuationError("Investiertes Kapital oder EBIT nach Steuern <= 0: FCFF-Modell nicht anwendbar")
    roc = after_tax_ebit / invested_capital                                         # (3.1)
    reinvestment = base["reinvestment"]                                             # Tab. 5.2
    reinvestment_rate = reinvestment / after_tax_ebit                               # (3.4)
    fcff = base["fcff"]                                                             # (3.6)

    # --- 2. Wachstum: fundamental, sonst historisch (Kap. 3.2)
    g_fundamental = reinvestment_rate * roc                                         # (3.2)
    g_historical = x.revenue / x.revenue_prev - 1 if x.revenue_prev else None
    if g_fundamental > 0:
        g_start, g_source = g_fundamental, "fundamental"
    elif g_historical is not None:
        g_start, g_source = g_historical, "historisches Umsatzwachstum"
    else:
        raise ValuationError("Weder fundamentales noch historisches Wachstum bestimmbar")
    g_start, g_source = cap_start_growth(g_start, g_source, notes)

    # --- 3. Kapitalkosten (Kap. 3.3)
    cost_of_equity = x.risk_free_rate + x.beta * x.equity_risk_premium              # (3.12) CAPM
    icr, icr_note = interest_coverage(x.ebit, x.interest_expense, x.interest_income)
    rating, spread, rating_note = synthetic_rating(icr, rating_table)
    notes += [n for n in (icr_note, rating_note) if n]
    cost_of_debt = (x.risk_free_rate + spread) * (1 - tax_rate)                     # (3.13)
    equity_weight = x.market_cap / (x.market_cap + x.debt)                          # (3.15)
    debt_weight = 1 - equity_weight                                                 # (3.16)
    wacc = equity_weight * cost_of_equity + debt_weight * cost_of_debt + wacc_shift # (2.4)

    # --- 4. Stabile Phase (Kap. 3.4)
    g_stable = floor_stable_growth(min(x.risk_free_rate, g_start), notes)          # (3.18)
    if g_stable_override is not None:
        g_stable = g_stable_override                                      
    roc_stable = min(roc, wacc + EXCESS_RETURN_CAP)                                 # (3.17)
    reinvestment_rate_stable = g_stable / roc_stable                                # (3.19)
    cost_of_equity_stable = x.risk_free_rate + BETA_STABLE * x.equity_risk_premium
    wacc_stable = (1 - x.debt_ratio_stable) * cost_of_equity_stable + x.debt_ratio_stable * cost_of_debt + wacc_shift
    if wacc_stable <= g_stable:
        raise ValuationError("WACC der stabilen Phase <= stabiles Wachstum: Terminal Value nicht definiert")

    company_type = classify(x.sector, g_historical, x.ebit, fcff)
    if company_type not in ("Mature", "Financial"):
        notes.append(f"Typ {company_type}: Standardparametrisierung verwendet (WI Kap. 4)")

    # --- 5. Projektion über 10 Jahre (Tab. 5.3)
    margin = x.ebit / x.revenue
    revenue = x.revenue
    projection = []
    for year in range(1, FORECAST_YEARS + 1):
        growth = interpolate(g_start, g_stable, year)
        rr = interpolate(reinvestment_rate, reinvestment_rate_stable, year)
        revenue = revenue * (1 + growth)
        fcff_year = revenue * margin * (1 - tax_rate) * (1 - rr)
        factor = (1 + wacc) ** year
        projection.append(ProjectionYear(year, growth, rr, revenue, fcff_year, factor, fcff_year / factor))

    # --- 6. Terminal Value (Tab. 5.4)
    after_tax_ebit_11 = projection[-1].base * margin * (1 - tax_rate) * (1 + g_stable)
    fcff_11 = after_tax_ebit_11 * (1 - reinvestment_rate_stable)
    terminal_value = fcff_11 / (wacc_stable - g_stable)                             # (3.24)
    pv_terminal = terminal_value / (1 + wacc) ** FORECAST_YEARS

    # --- 7. Vom Unternehmenswert zum Wert je Aktie
    pv_cash_flows = sum(p.present_value for p in projection)
    enterprise_value = pv_cash_flows + pv_terminal                                  # (3.25)
    non_operating_assets = x.cash + x.short_term_investments + x.long_term_investments
    equity_value = enterprise_value + non_operating_assets - x.debt                 # (3.26)
    value_per_share = equity_value / x.diluted_shares                               # (3.27)

    computed = {
        "tax_rate": tax_rate, "invested_capital": invested_capital, "after_tax_ebit": after_tax_ebit,
        "roc": roc, "reinvestment": reinvestment, "reinvestment_rate": reinvestment_rate, "fcff": fcff,
        "g_fundamental": g_fundamental, "g_historical": g_historical, "g_start": g_start, "g_source": g_source,
        "cost_of_equity": cost_of_equity, "icr": icr, "rating": rating, "default_spread": spread,
        "cost_of_debt": cost_of_debt, "equity_weight": equity_weight, "debt_weight": debt_weight, "wacc": wacc,
        "g_stable": g_stable, "roc_stable": roc_stable, "reinvestment_rate_stable": reinvestment_rate_stable,
        "cost_of_equity_stable": cost_of_equity_stable, "debt_ratio_stable": x.debt_ratio_stable,
        "wacc_stable": wacc_stable, "ebit_margin": margin,
    }
    terminal = {"cash_flow_next": fcff_11, "discount_rate": wacc_stable, "growth": g_stable,
                "terminal_value": terminal_value, "present_value": pv_terminal,
                "share_of_value": pv_terminal / enterprise_value}
    bridge = {"pv_cash_flows": pv_cash_flows, "pv_terminal": pv_terminal, "enterprise_value": enterprise_value,
              "non_operating_assets": non_operating_assets, "debt": x.debt, "equity_value": equity_value,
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


def value_fcfe(x: FcfeInputs, wacc_shift: float = 0.0, g_stable_override: float | None = None) -> Valuation:
    """wacc_shift verschiebt hier die Eigenkapitalkosten (FCFE wird mit ihnen abgezinst)."""
    notes = []
    if x.net_income <= 0:
        raise ValuationError("Jahresüberschuss <= 0: FCFE-Projektion nicht sinnvoll")
    if x.equity_prev <= 0:
        raise ValuationError("Eigenkapital des Vorjahres <= 0: ROE nicht bestimmbar")
    if x.diluted_shares <= 0 or x.share_price <= 0:
        raise ValuationError("Aktienanzahl oder Kurs fehlt")

    # --- 1. Kennzahlen des Basisjahres (Tab. 8.2)
    roe = x.net_income / x.equity_prev                                              # (3.8)
    payout = shareholder_payout(x.dividends_paid, x.net_share_repurchases)          # Dividenden + Rückkäufe
    equity_reinvestment = x.net_income - payout                                     # (3.9)
    equity_reinvestment_rate = equity_reinvestment / x.net_income                   # (3.10)
    fcfe = x.net_income - equity_reinvestment                                       # (3.7)
    payout_ratio = x.dividends_paid / x.net_income                                  # (3.11)

    # --- 2. Wachstum: fundamental, sonst historisch
    g_fundamental = equity_reinvestment_rate * roe
    g_historical = x.net_income / x.net_income_prev - 1 if x.net_income_prev > 0 else None
    if g_fundamental > 0:
        g_start, g_source = g_fundamental, "fundamental"
    elif g_historical is not None:
        g_start, g_source = g_historical, "historisches Gewinnwachstum"
    else:
        raise ValuationError("Weder fundamentales noch historisches Wachstum bestimmbar")
    g_start, g_source = cap_start_growth(g_start, g_source, notes)

    # --- 3. Eigenkapitalkosten und stabile Phase
    cost_of_equity = x.risk_free_rate + x.beta * x.equity_risk_premium + wacc_shift # (3.12)
    g_stable = floor_stable_growth(min(x.risk_free_rate, g_start), notes)
    if g_stable_override is not None:
        g_stable = g_stable_override
    cost_of_equity_stable = x.risk_free_rate + BETA_STABLE * x.equity_risk_premium + wacc_shift
    roe_stable = min(roe, cost_of_equity_stable + EXCESS_RETURN_CAP)                # (3.22)
    equity_reinvestment_rate_stable = g_stable / roe_stable                         # (3.23)
    if cost_of_equity_stable <= g_stable:
        raise ValuationError("Eigenkapitalkosten der stabilen Phase <= stabiles Wachstum")

    # --- 4. Projektion über 10 Jahre (Tab. 5.8)
    net_income = x.net_income
    projection = []
    for year in range(1, FORECAST_YEARS + 1):
        growth = interpolate(g_start, g_stable, year)
        rr = interpolate(equity_reinvestment_rate, equity_reinvestment_rate_stable, year)
        net_income = net_income * (1 + growth)
        fcfe_year = net_income * (1 - rr)
        factor = (1 + cost_of_equity) ** year
        projection.append(ProjectionYear(year, growth, rr, net_income, fcfe_year, factor, fcfe_year / factor))

    # --- 5. Terminal Value (Tab. 5.9) und Wert je Aktie
    fcfe_11 = projection[-1].base * (1 + g_stable) * (1 - equity_reinvestment_rate_stable)
    terminal_value = fcfe_11 / (cost_of_equity_stable - g_stable)
    pv_terminal = terminal_value / (1 + cost_of_equity) ** FORECAST_YEARS
    pv_cash_flows = sum(p.present_value for p in projection)
    equity_value = pv_cash_flows + pv_terminal          # FCFE führt direkt zum Eigenkapitalwert
    value_per_share = equity_value / x.diluted_shares

    computed = {
        "roe": roe, "shareholder_payout": payout, "equity_reinvestment": equity_reinvestment,
        "equity_reinvestment_rate": equity_reinvestment_rate, "fcfe": fcfe, "payout_ratio": payout_ratio,
        "g_fundamental": g_fundamental, "g_historical": g_historical, "g_start": g_start, "g_source": g_source,
        "cost_of_equity": cost_of_equity, "g_stable": g_stable, "cost_of_equity_stable": cost_of_equity_stable,
        "roe_stable": roe_stable, "equity_reinvestment_rate_stable": equity_reinvestment_rate_stable,
    }
    terminal = {"cash_flow_next": fcfe_11, "discount_rate": cost_of_equity_stable, "growth": g_stable,
                "terminal_value": terminal_value, "present_value": pv_terminal,
                "share_of_value": pv_terminal / equity_value}
    bridge = {"pv_cash_flows": pv_cash_flows, "pv_terminal": pv_terminal, "equity_value": equity_value,
              "diluted_shares": x.diluted_shares, "value_per_share": value_per_share}
    return Valuation(x.ticker, "FCFE", "Financial", computed, projection, terminal, bridge,
                     value_per_share, x.share_price, notes)