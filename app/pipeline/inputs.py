"""Phase 1 der Bewertung: Rohdaten eines Unternehmens zum Stichtag aus der Datenbank zusammenstellen.

Stichtagsregeln (bewusste Entscheidungen, in der Doku begründen):
- Basisjahr: die letzten vier Quartale mit Quartalsende <= Stichtag (TTM), Vorjahr: die vier davor.
- Bilanz: letztes Quartal (n) und das Quartal ein Jahr davor (n-1).
- Kurs: Schlusskurs am Stichtag bzw. letzter Handelstag davor.
- Marktkapitalisierung: Kurs x verwässerte Aktienanzahl des letzten Quartals.
- Risikofreier Zins: DGS10 am Stichtag bzw. letzter Wert davor.
- ERP und ICR-Tabelle: Wert des Kalenderjahres des Stichtags (wie im WI-Projekt).
- Beta: aus dem FMP-Profil (aktueller Wert) oder manuell vorgegeben.
- FK-Quote der stabilen Phase: Median der FK-Quoten aller S&P-500-Mitglieder desselben Sektors am Stichtag;
  bei weniger als 5 Vergleichsunternehmen die eigene FK-Quote (WI Kap. 3.4).
- Pfad: Finanzunternehmen (Sektor laut Profil) -> FCFE, alle anderen -> FCFF (WI Kap. 4).
"""

import statistics
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from pymongo.database import Database

from app.db.repository import (get_all_quarters, get_company, get_daily_value, get_index_changes,
                               get_last_quarters, get_price_on_or_before, get_prices, get_tickers_in_sector,
                               get_yearly_value)
from app.domain.beta import BETA_MONTHS, estimate_beta
from app.domain.fiscal_year import FiscalYear, IncompleteYear, combine_quarters
from app.domain.index_membership import members_at
from app.domain.valuation import (REPORT_DELAY_DAYS, FcfeInputs, FcffInputs, RatingClass, Valuation,
                                  ValuationError, classify, free_cash_flow_to_firm, shareholder_payout,
                                  value_fcfe, value_fcff)

RISK_FREE = "risk_free_rate"
ERP = "equity_risk_premium"
ICR = "icr_table"
MAX_PRICE_AGE_DAYS = 10     # älterer Kurs -> Aktie wurde vermutlich nicht mehr gehandelt
MARKET_INDEX = "^GSPC"      # S&P 500 als Marktportfolio für die Beta-Regression (app/importer/index_prices.py)
MIN_PEERS = 5               # weniger Vergleichsunternehmen -> eigene FK-Quote


@dataclass
class CollectedInputs:
    path: str                                       # "FCFF" oder "FCFE"
    inputs: FcffInputs | FcfeInputs
    rating_table: list[RatingClass] | None = None   # nur FCFF braucht die ICR-Tabelle
    sources: dict = field(default_factory=dict)     # woher kommt welcher Wert
    notes: list[str] = field(default_factory=list)


def value(year: FiscalYear | dict, name: str, required: bool = True) -> float:
    """Einen Wert aus einem Jahres- oder Quartalswert lesen; fehlt er -> Fehler bzw. 0."""
    data = year.values if isinstance(year, FiscalYear) else year["data"]
    number = data.get(name)
    if number is None:
        if required:
            raise ValuationError(f"Wert fehlt: {name}")
        return 0.0
    return float(number)


# --------------------------------------------------------------------------- gemeinsame Bausteine

def fcff_from_statements(income: FiscalYear | dict, cash: FiscalYear | dict) -> dict:
    """FCFF-Bausteine direkt aus GuV und Cashflow-Rechnung (FMP-Vorzeichen werden hier umgedreht)."""
    return free_cash_flow_to_firm(
        ebit=value(income, "operatingIncome"),
        income_tax_expense=value(income, "incomeTaxExpense"),
        income_before_tax=value(income, "incomeBeforeTax"),
        capex=-value(cash, "capitalExpenditure"),                        # FMP negativ -> Ausgabe positiv
        depreciation_amortization=value(income, "depreciationAndAmortization"),
        delta_working_capital=-value(cash, "changeInWorkingCapital"),   # Vorzeichen umdrehen (WI 3.1, Punkt 10)
    )


def net_share_repurchases(cash: FiscalYear | dict) -> float:
    """Rückkäufe stehen bei FMP negativ, Neuemissionen positiv -> Netto-Rückkauf als positiver Betrag (min. 0)."""
    repurchased = -value(cash, "commonStockRepurchased", required=False)
    issued = value(cash, "commonStockIssued", required=False)
    return max(repurchased - issued, 0.0)


def reported_until(day: datetime) -> datetime:
    """Letztes Quartalsende, dessen Zahlen am Stichtag schon veröffentlicht waren (kein Look-ahead).
    Annahme: Veröffentlichung 45 Tage nach Quartalsende (SEC-Frist 10-Q: 40 Tage, 10-K: 60 Tage)."""
    return day - timedelta(days=REPORT_DELAY_DAYS)


def load_statements(db: Database, ticker: str, day: datetime) -> dict:
    """TTM und Vorjahr (GuV), TTM Cashflow, Bilanz n und n-1 – nur Quartale, die am Stichtag bekannt waren."""
    known = reported_until(day)
    try:
        income_8 = get_last_quarters(db, ticker, "income_statement", known, count=8)
        cash_4 = get_last_quarters(db, ticker, "cash_flow_statement", known, count=4)
        balance_5 = get_last_quarters(db, ticker, "balance_sheet", known, count=5)
        if len(income_8) < 8 or len(balance_5) < 5:
            raise IncompleteYear("zu wenige Quartale bis zum Stichtag (benötigt: 8 GuV, 5 Bilanz)")
        income = combine_quarters(income_8[4:], "TTM GuV")
        income_prev = combine_quarters(income_8[:4], "Vorjahr GuV")
        cash = combine_quarters(cash_4, "TTM Cashflow")
    except IncompleteYear as exc:
        raise ValuationError(str(exc)) from exc
    if cash.period_end != income.period_end:
        raise ValuationError("GuV und Cashflow enden nicht im selben Quartal")
    return {"income": income, "income_prev": income_prev, "cash": cash,
            "balance": balance_5[-1], "balance_prev": balance_5[0], "last_income_quarter": income_8[-1]}


def load_market(db: Database, ticker: str, day: datetime, company: dict, beta: float | None) -> dict:
    """Kurs, risikofreier Zins, ERP und Beta zum Stichtag – samt Quellenangabe."""
    price = get_price_on_or_before(db, ticker, day)
    if price is None or (day - price["date"]).days > MAX_PRICE_AGE_DAYS:
        raise ValuationError("Kein aktueller Kurs zum Stichtag")
    risk_free = get_daily_value(db, RISK_FREE, day)
    erp = get_yearly_value(db, ERP, day.year - 1)   # Damodaran-Wert „Jahr X“ = Stand 31.12.X, bekannt ab Januar X+1
    if risk_free is None or erp is None:
        raise ValuationError("Kapitalmarktdaten fehlen (Zins oder ERP) – Excel-Import gelaufen?")
    if beta is None:
        start = day - timedelta(days=31 * (BETA_MONTHS + 2))           # etwas mehr als 5 Jahre Kurse laden
        estimate = estimate_beta(get_prices(db, ticker, start, day), get_prices(db, MARKET_INDEX, start, day), day)
        if estimate is not None:
            beta = estimate.beta
            beta_source = (f"Regression {estimate.months} Monatsrenditen gegen S&P 500 "
                           f"(Standardfehler {estimate.standard_error:.2f}, R² {estimate.r_squared:.2f})")
        else:
            beta = (company.get("data") or {}).get("beta")
            beta_source = "FMP-Profil (aktueller Wert) – zu wenige Monatskurse für die Regression"
            if beta is None:
                raise ValuationError("Kein Beta: zu wenige Kurse für die Regression und keins im Profil")
    else:
        beta_source = "manuell vorgegeben"
    return {
        "share_price": float(price["close"]), "beta": float(beta),
        "risk_free_rate": risk_free["value"], "equity_risk_premium": erp["value"],
        "sources": {
            "price": f"Schlusskurs vom {price['date']:%d.%m.%Y}",
            "risk_free_rate": f"DGS10 vom {risk_free['date']:%d.%m.%Y}",
            "equity_risk_premium": f"Damodaran {erp['year']}",
            "beta": beta_source,
        },
    }

# --------------------------------------------------------------------------- FK-Quote und Branchenmedian


def market_debt_ratio(db: Database, ticker: str, day: datetime) -> float | None:
    """FK-Quote = Schulden / (Marktkapitalisierung + Schulden) zum Stichtag (3.20); None, wenn Daten fehlen."""
    balance = get_last_quarters(db, ticker, "balance_sheet", reported_until(day), count=1)
    income = get_last_quarters(db, ticker, "income_statement", reported_until(day), count=1)
    price = get_price_on_or_before(db, ticker, day)
    if not balance or not income or price is None or (day - price["date"]).days > MAX_PRICE_AGE_DAYS:
        return None
    debt = balance[0]["data"].get("totalDebt")
    shares = income[0]["data"].get("weightedAverageShsOutDil")
    if debt is None or not shares:
        return None
    total = price["close"] * shares + debt
    return debt / total if total > 0 else None


_median_cache: dict[tuple[str, datetime], tuple[float | None, int]] = {}


def sector_median_debt_ratio(db: Database, sector: str | None, day: datetime) -> tuple[float | None, int]:
    """Median der FK-Quoten aller S&P-500-Mitglieder des Sektors am Stichtag. Rückgabe: (Median, Anzahl).
    Je Sektor und Stichtag nur einmal gerechnet (rund 80 Unternehmen × 3 Abfragen); der Zwischenspeicher gilt,
    bis das Programm neu startet – nach einem neuen Datenimport also den Container neu starten."""
    if not sector:
        return None, 0
    if (sector, day) not in _median_cache:
        members = members_at(get_index_changes(db), day)
        peers = [t for t in get_tickers_in_sector(db, sector) if t in members]
        ratios = [r for t in peers if (r := market_debt_ratio(db, t, day)) is not None]
        _median_cache[(sector, day)] = (statistics.median(ratios), len(ratios)) if ratios else (None, 0)
    return _median_cache[(sector, day)]


# --------------------------------------------------------------------------- FCFF und FCFE


def collect_fcff_inputs(db: Database, ticker: str, day: datetime, company: dict, beta: float | None,
                        debt_ratio_stable: float | None) -> CollectedInputs:
    s = load_statements(db, ticker, day)
    m = load_market(db, ticker, day, company, beta)
    icr = get_yearly_value(db, ICR, day.year)
    if icr is None:
        raise ValuationError("ICR-Tabelle fehlt – Excel-Import gelaufen?")
    notes = []

    shares = value(s["last_income_quarter"], "weightedAverageShsOutDil")
    market_cap = m["share_price"] * shares
    debt = value(s["balance"], "totalDebt")
    if debt_ratio_stable is not None:
        debt_ratio_source = "manuell vorgegeben"
    else:
        sector = company.get("sector")
        median, peers = sector_median_debt_ratio(db, sector, day)
        if median is not None and peers >= MIN_PEERS:
            debt_ratio_stable = median
            debt_ratio_source = f"Median S&P-500-Mitglieder, Sektor {sector} (n = {peers})"
        else:
            debt_ratio_stable = debt / (market_cap + debt)
            debt_ratio_source = f"eigene FK-Quote (nur {peers} Vergleichsunternehmen)"
            notes.append("Zu wenige Vergleichsunternehmen – eigene FK-Quote statt Branchenmedian")

    income, cash, balance, balance_prev = s["income"], s["cash"], s["balance"], s["balance_prev"]
    inputs = FcffInputs(
        ticker=ticker,
        sector=company.get("sector"),
        revenue=value(income, "revenue"),
        revenue_prev=value(s["income_prev"], "revenue"),
        ebit=value(income, "operatingIncome"),
        interest_expense=value(income, "interestExpense", required=False),
        interest_income=value(income, "interestIncome", required=False),
        income_tax_expense=value(income, "incomeTaxExpense"),
        income_before_tax=value(income, "incomeBeforeTax"),
        capex=-value(cash, "capitalExpenditure"),                        # FMP negativ -> Ausgabe positiv
        depreciation_amortization=value(income, "depreciationAndAmortization"),
        delta_working_capital=-value(cash, "changeInWorkingCapital"),   # Vorzeichen umdrehen (WI 3.1, Punkt 10)
        equity_prev=value(balance_prev, "totalStockholdersEquity"),
        debt_prev=value(balance_prev, "totalDebt"),
        cash_prev=value(balance_prev, "cashAndCashEquivalents"),
        debt=debt,
        cash=value(balance, "cashAndCashEquivalents"),
        short_term_investments=value(balance, "shortTermInvestments", required=False),
        long_term_investments=value(balance, "longTermInvestments", required=False),
        market_cap=market_cap,
        share_price=m["share_price"],
        diluted_shares=shares,
        beta=m["beta"],
        risk_free_rate=m["risk_free_rate"],
        equity_risk_premium=m["equity_risk_premium"],
        debt_ratio_stable=debt_ratio_stable,
    )
    table = [RatingClass(c["min_icr"], c["rating"], c["spread"]) for c in icr["classes"]]
    sources = {"base_period": f"{income.period_start:%m/%Y}–{income.period_end:%m/%Y}", **m["sources"],
               "icr_table": f"Damodaran {icr['year']}", "debt_ratio_stable": debt_ratio_source}
    return CollectedInputs("FCFF", inputs, table, sources, notes)


def collect_fcfe_inputs(db: Database, ticker: str, day: datetime, company: dict,
                        beta: float | None) -> CollectedInputs:
    s = load_statements(db, ticker, day)
    m = load_market(db, ticker, day, company, beta)
    cash = s["cash"]
    inputs = FcfeInputs(
        ticker=ticker,
        sector=company.get("sector"),
        net_income=value(s["income"], "netIncome"),
        net_income_prev=value(s["income_prev"], "netIncome"),
        equity_prev=value(s["balance_prev"], "totalStockholdersEquity"),
        dividends_paid=-value(cash, "dividendsPaid", required=False),   # FMP negativ -> Abfluss positiv
        net_share_repurchases=net_share_repurchases(cash),
        share_price=m["share_price"],
        diluted_shares=value(s["last_income_quarter"], "weightedAverageShsOutDil"),
        beta=m["beta"],
        risk_free_rate=m["risk_free_rate"],
        equity_risk_premium=m["equity_risk_premium"],
    )
    sources = {"base_period": f"{s['income'].period_start:%m/%Y}–{s['income'].period_end:%m/%Y}",
               **m["sources"]}
    return CollectedInputs("FCFE", inputs, None, sources, [])


# --------------------------------------------------------------------------- Einstieg


def collect_inputs(db: Database, ticker: str, day: datetime, beta: float | None = None,
                   debt_ratio_stable: float | None = None) -> CollectedInputs:
    """Wählt den Pfad nach dem Sektor (WI Kap. 4) und sammelt die passenden Rohdaten."""
    company = get_company(db, ticker) or {}
    if classify(company.get("sector"), None, None, None) == "Financial":
        return collect_fcfe_inputs(db, ticker, day, company, beta)
    return collect_fcff_inputs(db, ticker, day, company, beta, debt_ratio_stable)


def evaluate(collected: CollectedInputs, wacc_shift: float = 0.0,
             g_stable_override: float | None = None) -> Valuation:
    """Rechnet den passenden Pfad; Hinweise aus der Datensammlung werden vorangestellt.
    wacc_shift / g_stable_override nur für Szenarien (Regler, Sensitivität)."""
    if collected.path == "FCFE":
        valuation = value_fcfe(collected.inputs, wacc_shift, g_stable_override)
    else:
        valuation = value_fcff(collected.inputs, collected.rating_table, wacc_shift, g_stable_override)
    valuation.notes = collected.notes + valuation.notes
    return valuation


def sensitivity(collected: CollectedInputs, base: Valuation, wacc_steps=(-0.02, -0.01, 0.0, 0.01, 0.02),
                g_steps=(-0.01, -0.005, 0.0, 0.005, 0.01)) -> dict:
    """Fairer Wert je Aktie für Kombinationen aus Diskontierungssatz und Dauerwachstum (WI Tab. 9.1).
    Nicht rechenbare Kombinationen (z. B. Wachstum >= Kapitalkosten) bleiben None."""
    discount = base.computed.get("wacc", base.computed["cost_of_equity"])
    g_base = base.computed["g_stable"]
    values = []
    for dw in wacc_steps:
        row = []
        for dg in g_steps:
            try:
                row.append(evaluate(collected, dw, g_base + dg).intrinsic_value)
            except (ValuationError, ZeroDivisionError):
                row.append(None)
        values.append(row)
    return {"discount_rates": [discount + dw for dw in wacc_steps],
            "growth_rates": [g_base + dg for dg in g_steps], "values": values}


# --------------------------------------------------------------------------- Cashflow-Verlauf (Grafik G)


def cash_flow_history(db: Database, ticker: str, day: datetime, path: str, years: int = 10) -> list[dict]:
    """Free Cashflow der letzten 12 Monate zu jedem Quartalsende vor dem Stichtag – mit denselben Formeln
    wie im Basisjahr. Rückgabe chronologisch: [{"period_end": datetime, "value": float}, ...]."""
    known = reported_until(day)                     # nur Quartale, die am Stichtag veröffentlicht waren
    income = {q["period_end"]: q for q in get_all_quarters(db, ticker, "income_statement") if q["period_end"] <= known}
    cash = {q["period_end"]: q for q in get_all_quarters(db, ticker, "cash_flow_statement") if q["period_end"] <= known}
    ends = sorted(set(income) & set(cash))          # nur Quartale, für die beide Berichte vorliegen
    cutoff = datetime(day.year - years, day.month, min(day.day, 28), tzinfo=day.tzinfo)
    history = []
    for i in range(3, len(ends)):
        if ends[i] < cutoff:
            continue
        window = ends[i - 3:i + 1]                  # vier Quartale = letzte 12 Monate
        try:
            inc = combine_quarters([income[e] for e in window], "TTM GuV")
            cf = combine_quarters([cash[e] for e in window], "TTM Cashflow")
            if path == "FCFE":                      # gleiche Formeln wie in der Bewertung
                amount = shareholder_payout(-value(cf, "dividendsPaid", required=False), net_share_repurchases(cf))
            else:
                amount = fcff_from_statements(inc, cf)["fcff"]
        except (IncompleteYear, ValuationError):
            continue                                # Lücke in den Quartalen oder Wert fehlt -> Punkt auslassen
        history.append({"period_end": ends[i], "value": amount})
    return history