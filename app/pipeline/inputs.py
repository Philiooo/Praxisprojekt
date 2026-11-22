"""Phase 1 der Bewertung: Rohdaten eines Unternehmens zum Stichtag aus der Datenbank zusammenstellen.

Stichtagsregeln (bewusste Entscheidungen, in der Doku begründen):
- Ein Quartal zählt ab dem Tag, an dem der Bericht bei der SEC eingereicht wurde (filing_date). Fehlt das Datum
  oder ist es unplausibel, gilt die Ersatzregel: 45 Tage nach Quartalsende (known_at).
- Basisjahr: die letzten vier bekannten Quartale (TTM), Vorjahr: die vier davor.
- Normalisierung: bis zu fünf Jahresblöcke aus den letzten 20 bekannten Quartalen; für die Kapitalisierung von
  Forschung und Entwicklung der F&E-Aufwand von bis zu 15 Jahren (5 Jahre Normalisierung + bis zu 10 Jahre
  Nutzungsdauer). Die Nutzungsdauer hängt von der Branche ab (Damodaran, rd_life.py).
- Bilanz: letztes Quartal (n) und das Quartal ein Jahr davor (n-1).
- Kurs: Schlusskurs am Stichtag bzw. letzter Handelstag davor.
- Marktkapitalisierung: Kurs x verwässerte Aktienanzahl des letzten Quartals.
- Risikofreier Zins: DGS10 am Stichtag bzw. letzter Wert davor.
- ERP: Damodaran-Wert des Vorjahres (Stand 31.12., erst danach veröffentlicht).
- ICR-Tabelle: Fassung des Stichtagsjahres (Damodaran veröffentlicht sie im Januar).
- Beta: Regression der 60 Monatsrenditen vor dem Stichtag gegen den S&P 500; bei zu wenigen Kursen das
  Profil-Beta (aktueller Wert), oder manuell vorgegeben.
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
from app.domain.rd_life import RD_LIFE_MAX, rd_life
from app.domain.valuation import (MIN_NORMALIZATION_YEARS, NORMALIZATION_YEARS, REPORT_DELAY_DAYS, FcfeInputs, FcffInputs,
                                  PastYear, RatingClass, Valuation, ValuationError, classify,
                                  free_cash_flow_to_firm, marginal_tax_rate, research_asset, shareholder_payout,
                                  value_fcfe, value_fcff)

RISK_FREE = "risk_free_rate"
ERP = "equity_risk_premium"
ICR = "icr_table"
MAX_PRICE_AGE_DAYS = 10     # älterer Kurs -> Aktie wurde vermutlich nicht mehr gehandelt
MARKET_INDEX = "^GSPC"      # S&P 500 als Marktportfolio für die Beta-Regression (app/importer/index_prices.py)
MIN_PEERS = 5               # weniger Vergleichsunternehmen -> eigene FK-Quote
MIN_FILING_LAG_DAYS = 10    # Einreichung früher als 10 Tage nach Quartalsende ist unplausibel -> Ersatzregel
SPARE_QUARTERS = 3          # so viele neueste Quartale können am Stichtag noch nicht eingereicht sein
RD_FIELD = "researchAndDevelopmentExpenses"
INCOME_QUARTERS = 4 * (NORMALIZATION_YEARS + RD_LIFE_MAX)       # 5 Jahre Normalisierung + bis zu 10 Jahre F&E davor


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

def fcff_from_statements(income: FiscalYear | dict, cash: FiscalYear | dict, rd_net: float = 0.0,
                         loss_without_tax: bool = False) -> dict:
    """FCFF-Bausteine direkt aus GuV und Cashflow-Rechnung (FMP-Vorzeichen werden hier umgedreht).
    rd_net und loss_without_tax: siehe free_cash_flow_to_firm."""
    return free_cash_flow_to_firm(
        ebit=value(income, "operatingIncome"),
        income_tax_expense=value(income, "incomeTaxExpense"),
        income_before_tax=value(income, "incomeBeforeTax"),
        capex=-value(cash, "capitalExpenditure"),                        # FMP negativ -> Ausgabe positiv
        depreciation_amortization=value(income, "depreciationAndAmortization"),
        delta_working_capital=-value(cash, "changeInWorkingCapital"),   # Vorzeichen umdrehen (WI 3.1, Punkt 10)
        rd_net=rd_net, loss_without_tax=loss_without_tax,
    )


def net_share_repurchases(cash: FiscalYear | dict) -> float:
    """Rückkäufe stehen bei FMP negativ, Neuemissionen positiv -> Netto-Rückkauf als positiver Betrag (min. 0)."""
    repurchased = -value(cash, "commonStockRepurchased", required=False)
    issued = value(cash, "commonStockIssued", required=False)
    return max(repurchased - issued, 0.0)


def known_at(quarter: dict) -> datetime:
    """Tag, ab dem die Zahlen eines Quartals öffentlich bekannt waren (kein Look-ahead): das Einreichungsdatum
    des Berichts bei der SEC. Fehlt es oder ist es unplausibel (weniger als 10 Tage nach Quartalsende, etwa bei
    sehr alten Datensätzen), gilt die Ersatzregel 45 Tage nach Quartalsende (SEC-Frist 10-Q: 40 Tage)."""
    filed = quarter.get("filing_date")
    if filed is None or (filed - quarter["period_end"]).days < MIN_FILING_LAG_DAYS:
        return quarter["period_end"] + timedelta(days=REPORT_DELAY_DAYS)
    return filed


def known_quarters(db: Database, ticker: str, statement_type: str, day: datetime, count: int) -> list[dict]:
    """Die letzten `count` Quartale, die am Stichtag bekannt waren, chronologisch."""
    candidates = get_last_quarters(db, ticker, statement_type, day, count=count + SPARE_QUARTERS)
    return [q for q in candidates if known_at(q) <= day][-count:]


def load_statements(db: Database, ticker: str, day: datetime) -> dict:
    """TTM und Vorjahr (GuV), TTM Cashflow, Bilanz n und n-1 – nur Quartale, die am Stichtag bekannt waren.
    Dazu die Jahresblöcke für die Normalisierung ("blocks"), der F&E-Aufwand je Jahr ("rd_by_year") und die
    Nutzungsdauer der F&E nach der Branche des Unternehmens ("rd_life", "rd_life_source")."""
    try:
        income_all = known_quarters(db, ticker, "income_statement", day, count=INCOME_QUARTERS)
        if len(income_all) < 8:
            raise IncompleteYear("zu wenige Quartale bis zum Stichtag (benötigt: 8 GuV, 5 Bilanz)")
        # Cashflow und Bilanz bis zum selben Quartal wie die GuV (alle drei stehen im selben Bericht)
        last_end = income_all[-1]["period_end"]
        cash_all = get_last_quarters(db, ticker, "cash_flow_statement", last_end, count=4 * NORMALIZATION_YEARS)
        balance_all = get_last_quarters(db, ticker, "balance_sheet", last_end, count=4 * NORMALIZATION_YEARS + 1)
        if len(balance_all) < 5:
            raise IncompleteYear("zu wenige Quartale bis zum Stichtag (benötigt: 8 GuV, 5 Bilanz)")
        income = combine_quarters(income_all[-4:], "TTM GuV")
        income_prev = combine_quarters(income_all[-8:-4], "Vorjahr GuV")
        cash = combine_quarters(cash_all[-4:], "TTM Cashflow")
    except IncompleteYear as exc:
        raise ValuationError(str(exc)) from exc
    if cash.period_end != income.period_end:
        raise ValuationError("GuV und Cashflow enden nicht im selben Quartal")
    statements = {"income": income, "income_prev": income_prev, "cash": cash, "balance": balance_all[-1],
                  "balance_prev": balance_all[-5], "last_income_quarter": income_all[-1]}
    statements["blocks"], statements["rd_by_year"] = year_blocks(income_all, cash_all, balance_all, statements)
    statements["rd_life"], statements["rd_life_source"] = company_rd_life(db, ticker)
    return statements


def company_rd_life(db: Database, ticker: str) -> tuple[int, str]:
    """Nutzungsdauer der F&E nach der Branche im FMP-Profil (Damodaran, rd_life.py). Rückgabe: (Jahre, Quelle)."""
    return rd_life((get_company(db, ticker) or {}).get("industry"))


def year_blocks(income_all: list[dict], cash_all: list[dict], balance_all: list[dict],
                base: dict) -> tuple[list[dict], list[float]]:
    """Zerlegt die bekannten Quartale rückwärts in Jahresblöcke (je vier Quartale), neuester zuerst.
    Rückgabe: (Blöcke mit GuV, Cashflow und Bilanz des Vorjahres – höchstens NORMALIZATION_YEARS,
    F&E-Aufwand je Jahr – so weit die Quartale lückenlos reichen). Block 0 ist das Basisjahr."""
    cash_by_end = {q["period_end"]: q for q in cash_all}
    balance_by_end = {q["period_end"]: q for q in balance_all}
    blocks, rd_by_year = [], []
    for i in range(len(income_all) // 4):
        end = len(income_all) - 4 * i
        quarters = income_all[end - 4:end]
        try:
            income = combine_quarters(quarters, f"Jahr bis {quarters[-1]['period_end']:%m/%Y}")
        except IncompleteYear:
            break                                       # Lücke in den Quartalen: ältere Jahre nicht mehr verwenden
        rd_by_year.append(value(income, RD_FIELD, required=False))
        if i == 0:                                      # Basisjahr: dieselben Objekte wie in der Bewertung
            blocks.append({"income": base["income"], "cash": base["cash"], "balance_prev": base["balance_prev"]})
            continue
        if len(blocks) != i or i >= NORMALIZATION_YEARS or end - 5 < 0:
            continue                                    # nur noch F&E sammeln
        balance_prev = balance_by_end.get(income_all[end - 5]["period_end"])       # Quartal vor Beginn des Blocks
        cash_quarters = [cash_by_end.get(q["period_end"]) for q in quarters]
        if balance_prev is None or None in cash_quarters:
            continue
        try:
            cash = combine_quarters(cash_quarters, "Cashflow")
        except IncompleteYear:
            continue
        blocks.append({"income": income, "cash": cash, "balance_prev": balance_prev})
    return blocks, rd_by_year


def fcff_past_years(statements: dict) -> list[PastYear]:
    """Je Jahresblock Gewinn, Reinvestition und Kapital für die Normalisierung im FCFF-Pfad – mit kapitalisierter
    F&E, sonst dieselben Formeln wie im Basisjahr. Verlustjahre zählen mit Steuersatz 0."""
    rd, life, years = statements["rd_by_year"], statements["rd_life"], []
    for i, block in enumerate(statements["blocks"]):
        rd_net = rd[i] - research_asset(rd[i:], life)[1]
        try:
            base = fcff_from_statements(block["income"], block["cash"], rd_net, loss_without_tax=True)
            balance = block["balance_prev"]
            capital = (value(balance, "totalStockholdersEquity") + value(balance, "totalDebt")
                       - value(balance, "cashAndCashEquivalents") + research_asset(rd[i + 1:], life)[0])
        except ValuationError:
            break                                       # Wert fehlt: ältere Jahre nicht mehr verwenden
        years.append(PastYear(f"{block['income'].period_start:%m/%Y}–{block['income'].period_end:%m/%Y}",
                              base["after_tax_ebit_adjusted"], base["reinvestment_adjusted"], capital))
    return years


def fcfe_past_years(statements: dict) -> list[PastYear]:
    """Je Jahresblock Jahresüberschuss, einbehaltener Gewinn und Eigenkapital des Vorjahres (FCFE-Pfad)."""
    years = []
    for block in statements["blocks"]:
        income, cash = block["income"], block["cash"]
        try:
            net_income = value(income, "netIncome")
            payout = shareholder_payout(-value(cash, "dividendsPaid", required=False), net_share_repurchases(cash))
            capital = value(block["balance_prev"], "totalStockholdersEquity")
        except ValuationError:
            break
        years.append(PastYear(f"{income.period_start:%m/%Y}–{income.period_end:%m/%Y}", net_income,
                              net_income - payout, capital))
    return years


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
    income = known_quarters(db, ticker, "income_statement", day, count=1)
    balance = get_last_quarters(db, ticker, "balance_sheet", income[0]["period_end"], count=1) if income else []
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


def known_source(quarter: dict) -> str:
    """Quellenangabe: letztes verwendetes Quartal und seit wann es bekannt war."""
    rule = "eingereicht" if known_at(quarter) == quarter.get("filing_date") else "Ersatzregel 45 Tage:"
    return f"Quartal bis {quarter['period_end']:%d.%m.%Y}, {rule} {known_at(quarter):%d.%m.%Y}"


def normalization_source(past_years: list[PastYear]) -> str:
    if len(past_years) < MIN_NORMALIZATION_YEARS:
        return "nicht normalisiert (zu wenige Jahre)"
    used = past_years[:NORMALIZATION_YEARS]
    return f"Summen über {len(used)} Jahre ({used[-1].label.split('–')[0]}–{used[0].label.split('–')[1]})"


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
    # Weiterentwicklung nach Damodaran: F&E kapitalisieren, Basisjahr normalisieren, gesetzlicher Steuersatz
    rd, life = s["rd_by_year"], s["rd_life"]
    past_years = fcff_past_years(s)
    if len(past_years) < MIN_NORMALIZATION_YEARS:
        notes.append(f"Nur {len(past_years)} Jahr(e) Daten – Basisjahr nicht normalisiert")
    if rd[0] > 0 and len(rd) <= life:
        notes.append(f"F&E-Aufwand nur für {len(rd)} Jahr(e) vorhanden – kapitalisierte Forschung unterschätzt")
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
        marginal_tax_rate=marginal_tax_rate(day.year),
        rd_expense=rd[0],
        rd_amortization=research_asset(rd, life)[1],
        rd_asset_prev=research_asset(rd[1:], life)[0],
        rd_life=life,
        roc_cap_on_stable_wacc=True,
        past_years=past_years,
    )
    table = [RatingClass(c["min_icr"], c["rating"], c["spread"]) for c in icr["classes"]]
    sources = {"base_period": f"{income.period_start:%m/%Y}–{income.period_end:%m/%Y}", **m["sources"],
               "icr_table": f"Damodaran {icr['year']}", "debt_ratio_stable": debt_ratio_source,
               "known": known_source(s["last_income_quarter"]),
               "marginal_tax_rate": f"US-Körperschaftsteuer (Bund) {day.year}",
               "rd": f"F&E-Aufwand aus {len(rd)} Jahren, Nutzungsdauer {life} Jahre",
               "rd_life": s["rd_life_source"],
               "normalization": normalization_source(past_years)}
    return CollectedInputs("FCFF", inputs, table, sources, notes)


def collect_fcfe_inputs(db: Database, ticker: str, day: datetime, company: dict,
                        beta: float | None) -> CollectedInputs:
    s = load_statements(db, ticker, day)
    m = load_market(db, ticker, day, company, beta)
    cash = s["cash"]
    past_years = fcfe_past_years(s)
    notes = ([f"Nur {len(past_years)} Jahr(e) Daten – Basisjahr nicht normalisiert"]
             if len(past_years) < MIN_NORMALIZATION_YEARS else [])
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
        past_years=past_years,
    )
    sources = {"base_period": f"{s['income'].period_start:%m/%Y}–{s['income'].period_end:%m/%Y}",
               **m["sources"], "known": known_source(s["last_income_quarter"]),
               "normalization": normalization_source(past_years)}
    return CollectedInputs("FCFE", inputs, None, sources, notes)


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
    # nur Quartale, die am Stichtag bekannt waren (Cashflow steht im selben Bericht wie die GuV)
    income = {q["period_end"]: q for q in get_all_quarters(db, ticker, "income_statement") if known_at(q) <= day}
    cash = {q["period_end"]: q for q in get_all_quarters(db, ticker, "cash_flow_statement") if q["period_end"] in income}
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