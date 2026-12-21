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
- Beta (seit Modell 2.3): Bottom-up nach Damodaran – Median der Betas der S&P-500-Mitglieder derselben Branche
  am Stichtag (bei weniger als 5 Werten: desselben Sektors), außer bei Banken um die Verschuldung bereinigt und
  mit der eigenen Verschuldung zurückgerechnet. Jedes Beta ist eine Regression der 60 Monatsrenditen vor dem
  Stichtag gegen den S&P 500. Zu wenige Vergleichsunternehmen: eigenes Regressions-Beta, bei zu wenigen Kursen
  das Profil-Beta (aktueller Wert). Oder manuell vorgegeben.
- FK-Quote der stabilen Phase: Median der FK-Quoten aller S&P-500-Mitglieder desselben Sektors am Stichtag;
  bei weniger als 5 Vergleichsunternehmen die eigene FK-Quote (WI Kap. 3.4).
- Pfad: Finanzunternehmen (Sektor laut Profil) sowie REITs und regulierte Versorger (Modell 2.7.0, Dividendenmodell)
  -> FCFE, alle anderen -> FCFF (WI Kap. 4).
- Leasing (Modell 2.5.5): capitalLeaseObligations der Bilanz ein Jahr zuvor. FMP rechnet die Leasingschulden bereits
  in totalDebt ein (geprüft an McDonald's, Costco, Starbucks); hier wird nur der Betrag für den Zinsanteil gebraucht.
- Minderheitsanteile und Vorzugsaktien (Modell 2.5.5): minorityInterest und preferredStock des letzten Quartals.
- Nicht-Banken (Modell 2.6.0): Zahlungsnetzwerke, Börsen, Datenanbieter, Versicherungsmakler laufen im FCFF-Pfad; ihre
  Vergleichsgruppe für Beta und Kapitalstruktur sind diese Unternehmen selbst, nicht die Banken (peer_group).
- Modell 2.8.0: (1) Marketing (sellingAndMarketingExpenses) wird wie die Forschung kapitalisiert, aber nur dort, wo FMP es
  getrennt ausweist (rund ein Drittel der Unternehmen; sonst steckt es in den Verwaltungskosten). Der Posten enthält auch
  den Vertrieb, nicht nur Werbung; die Nutzungsdauer von 3 Jahren ist eine eigene Annahme. (2) Das Bottom-up-Beta wird
  zusätzlich um die Kasse der Vergleichsunternehmen bereinigt (Damodaran: Beta der operativen Geschäfte). (3) Dauerwachstum
  und gleitende Kapitalkosten: Schalter in den Eingaben (valuation.py).
"""

import statistics
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from pymongo.database import Database

from app.db.repository import (get_all_quarters, get_company, get_daily_value, get_index_changes,
                               get_last_quarters, get_price_on_or_before, get_prices, get_tickers_in_sector,
                               get_yearly_value)
from app.domain.beta import (BETA_MONTHS, BOTTOM_UP_MIN_PEERS, beta_from_returns, estimate_beta, month_end_closes,
                             monthly_returns, peer_median, relever, unlever)
from app.domain.cycle import (CYCLE_TRANSITION_YEARS, CYCLE_YEARS, Cycle, assess_cycle, revenue_sensitivity,
                               temporary_loss)
from app.domain.fiscal_year import FiscalYear, IncompleteYear, combine_quarters
from app.domain.index_membership import members_at
from app.domain.rd_life import RD_LIFE_MAX, rd_life
from app.domain.valuation import (GROWTH_TRIGGER, MARKETING_LIFE_YEARS, MIN_NORMALIZATION_YEARS, NORMALIZATION_YEARS, REPORT_DELAY_DAYS, FcfeInputs, FcffInputs,
                                  DIVIDEND_GROUPS, FINANCIAL_SERVICES_SECTOR, NON_BANK_GROUP, PastYear, RatingClass, Valuation,
                                  ValuationError, classify, dividend_group, free_cash_flow_to_firm,
                                  is_non_bank_financial, marginal_tax_rate, peer_group, uses_equity_path, research_asset, shareholder_payout, value_fcfe,
                                  value_fcff)

RISK_FREE = "risk_free_rate"
ERP = "equity_risk_premium"
ICR = "icr_table"
MAX_PRICE_AGE_DAYS = 10     # älterer Kurs -> Aktie wurde vermutlich nicht mehr gehandelt
MARKET_INDEX = "^GSPC"      # S&P 500 als Marktportfolio für die Beta-Regression (app/importer/index_prices.py)
MIN_PEERS = 5               # weniger Vergleichsunternehmen -> eigene FK-Quote
MIN_FILING_LAG_DAYS = 10    # Einreichung früher als 10 Tage nach Quartalsende ist unplausibel -> Ersatzregel
SPARE_QUARTERS = 3          # so viele neueste Quartale können am Stichtag noch nicht eingereicht sein
RD_FIELD = "researchAndDevelopmentExpenses"
MARKETING_FIELD = "sellingAndMarketingExpenses"   # Modell 2.8.0; nur bei rund einem Drittel der Unternehmen getrennt ausgewiesen
CAPITALIZE_MARKETING = True                 # Modell 2.8.x: False = Marketing wie bisher als laufende Kosten (Schalter für Gegenproben)
CASH_CORRECTED_BETA = True                  # Modell 2.8.0: Beta der Vergleichsunternehmen um Verschuldung UND Kasse bereinigen
MAX_CASH_RATIO = 0.9                        # Kasse ÷ Unternehmenswert ab hier ist das Beta der Vergleichsfirma nicht mehr brauchbar
LEASE_FIELD = "capitalLeaseObligations"     # Leasingschulden; in totalDebt enthalten (Modell 2.5.5)
INCOME_QUARTERS = 4 * (NORMALIZATION_YEARS + RD_LIFE_MAX)       # 5 Jahre Normalisierung + bis zu 10 Jahre F&E davor


@dataclass
class CollectedInputs:
    path: str                                       # "FCFF" oder "FCFE"
    inputs: FcffInputs | FcfeInputs
    rating_table: list[RatingClass] | None = None   # nur FCFF braucht die ICR-Tabelle
    sources: dict = field(default_factory=dict)     # woher kommt welcher Wert
    notes: list[str] = field(default_factory=list)
    beta_detail: dict = field(default_factory=dict)  # Bottom-up-Beta: eigenes Beta, Median, Gruppe (für den Rechenweg)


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
        cash_all = get_last_quarters(db, ticker, "cash_flow_statement", last_end, count=4 * CYCLE_YEARS)
        balance_all = get_last_quarters(db, ticker, "balance_sheet", last_end, count=4 * CYCLE_YEARS + 1)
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
    statements["blocks"], statements["rd_by_year"], statements["mk_by_year"] = year_blocks(
        income_all, cash_all, balance_all, statements)
    statements["mk_life"] = MARKETING_LIFE_YEARS
    statements["years"] = yearly_figures(income_all)
    statements["rd_life"], statements["rd_life_source"] = company_rd_life(db, ticker)
    return statements


def yearly_figures(income_all: list[dict], years: int = CYCLE_YEARS + 1) -> list[tuple[float, float]]:
    """Umsatz und EBIT je Jahresblock aus vier Quartalen, neuestes Jahr zuerst (Modell 2.5). Bricht bei einer Lücke
    in den Quartalen, einem fehlenden Wert oder Umsatz <= 0 ab."""
    figures = []
    for i in range(min(len(income_all) // 4, years)):
        end = len(income_all) - 4 * i
        try:
            year = combine_quarters(income_all[end - 4:end], "Zyklus")
        except IncompleteYear:
            break
        revenue, ebit = year.values.get("revenue"), year.values.get("operatingIncome")
        if not revenue or revenue <= 0 or ebit is None:
            break
        figures.append((revenue, ebit))
    return figures


def revenue_growth(figures: list[tuple[float, float]]) -> list[float]:
    """Umsatzwachstum je Jahr gegenüber dem Vorjahr, neuestes zuerst."""
    return [figures[i][0] / figures[i + 1][0] - 1 for i in range(len(figures) - 1)]


MIN_MARKET_COMPANIES = 50      # weniger Unternehmen mit Daten in einem Jahr -> Konjunkturreihe endet dort
_market_growth_cache: dict[datetime, list[float]] = {}


def market_revenue_growth(db: Database, day: datetime) -> list[float]:
    """Konjunktur aus den eigenen Daten (Modell 2.5): je Jahr, neuestes zuerst, der Median des Umsatzwachstums aller
    S&P-500-Mitglieder am Stichtag – nur Quartale, die am Stichtag bekannt waren. Je Stichtag einmal gerechnet."""
    if day not in _market_growth_cache:
        per_year: list[list[float]] = [[] for _ in range(CYCLE_YEARS)]
        for ticker in members_at(get_index_changes(db), day):
            quarters = known_quarters(db, ticker, "income_statement", day, count=4 * (CYCLE_YEARS + 1))
            for i, growth in enumerate(revenue_growth(yearly_figures(quarters))):
                per_year[i].append(growth)
        series = []
        for values in per_year:
            if len(values) < MIN_MARKET_COMPANIES:
                break
            series.append(statistics.median(values))
        _market_growth_cache[day] = series
    return _market_growth_cache[day]


def pct_de(x: float) -> str:
    return f"{x * 100:.1f} %".replace(".", ",")


def cycle_note(cycle: Cycle, current: float) -> str:
    """Hinweis für die Oberfläche: Warum gilt das Unternehmen als zyklisch, und wohin läuft die Marge?"""
    reason = (f"Zyklisch (Umsatz-Beta {cycle.sensitivity.beta:.1f})".replace(".", ",") if cycle.cyclical
              else "Vorübergehender Verlust")
    return (f"{reason}: Die operative Marge läuft in "
            f"{CYCLE_TRANSITION_YEARS} Jahren von {pct_de(current)} auf den Median der letzten {len(cycle.margins)} "
            f"Jahre ({pct_de(cycle.median_margin)}) (Modell 2.5).")


def company_rd_life(db: Database, ticker: str) -> tuple[int, str]:
    """Nutzungsdauer der F&E nach der Branche im FMP-Profil (Damodaran, rd_life.py). Rückgabe: (Jahre, Quelle)."""
    return rd_life((get_company(db, ticker) or {}).get("industry"))


def year_blocks(income_all: list[dict], cash_all: list[dict], balance_all: list[dict],
                base: dict) -> tuple[list[dict], list[float], list[float]]:
    """Zerlegt die bekannten Quartale rückwärts in Jahresblöcke (je vier Quartale), neuester zuerst.
    Rückgabe: (Blöcke mit GuV, Cashflow und Bilanz des Vorjahres – höchstens CYCLE_YEARS (10, für zyklische
    Unternehmen; sonst werden davon nur NORMALIZATION_YEARS genutzt),
    F&E-Aufwand je Jahr und Marketingaufwand je Jahr (Modell 2.8.0) – so weit die Quartale lückenlos reichen).
    Block 0 ist das Basisjahr."""
    cash_by_end = {q["period_end"]: q for q in cash_all}
    balance_by_end = {q["period_end"]: q for q in balance_all}
    blocks, rd_by_year, mk_by_year = [], [], []
    for i in range(len(income_all) // 4):
        end = len(income_all) - 4 * i
        quarters = income_all[end - 4:end]
        try:
            income = combine_quarters(quarters, f"Jahr bis {quarters[-1]['period_end']:%m/%Y}")
        except IncompleteYear:
            break                                       # Lücke in den Quartalen: ältere Jahre nicht mehr verwenden
        rd_by_year.append(value(income, RD_FIELD, required=False))
        mk_by_year.append(value(income, MARKETING_FIELD, required=False))
        if i == 0:                                      # Basisjahr: dieselben Objekte wie in der Bewertung
            blocks.append({"income": base["income"], "cash": base["cash"], "balance_prev": base["balance_prev"]})
            continue
        if len(blocks) != i or i >= CYCLE_YEARS or end - 5 < 0:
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
    return blocks, rd_by_year, marketing_series(mk_by_year)


def marketing_series(mk_by_year: list[float], life: int = MARKETING_LIFE_YEARS) -> list[float]:
    """Marketing zählt nur, wenn FMP es über alle Jahre positiv ausweist, die Abschreibung und Normalisierung brauchen
    (Nutzungsdauer + Normalisierungsjahre). Sonst fehlen frühere Jahre, und die ganze Ausgabe des Basisjahres würde als
    Netto-Investition gelten (Sysco: Wert 65 $ → 229 $); negative Werte (GE) sind Datenfehler. Dann gilt: kein Marketing."""
    needed = life + NORMALIZATION_YEARS
    if not CAPITALIZE_MARKETING or len(mk_by_year) < needed or any(v <= 0 for v in mk_by_year[:needed]):
        return [0.0] * len(mk_by_year)
    return mk_by_year


def intangible_net(statements: dict, i: int) -> float:
    """Netto-Investition des Jahres i (0 = Basisjahr) in Forschung und Marketing: Aufwand minus Abschreibung des bis
    dahin kapitalisierten Bestands (Modell 2.8.0: Marketing zusätzlich zur Forschung)."""
    rd, life, mk, mk_life = (statements["rd_by_year"], statements["rd_life"],
                             statements["mk_by_year"], statements["mk_life"])
    return (rd[i] - research_asset(rd[i:], life)[1]) + (mk[i] - research_asset(mk[i:], mk_life)[1])


def intangible_asset(statements: dict, i: int) -> float:
    """Kapitalisierte Forschung und Marketing am Ende des Jahres i (0 = Basisjahr; 1 = Beginn des Basisjahres)."""
    rd, life, mk, mk_life = (statements["rd_by_year"], statements["rd_life"],
                             statements["mk_by_year"], statements["mk_life"])
    return research_asset(rd[i:], life)[0] + research_asset(mk[i:], mk_life)[0]


def fcff_past_years(statements: dict) -> list[PastYear]:
    """Je Jahresblock Gewinn, Reinvestition und Kapital für die Normalisierung im FCFF-Pfad – mit kapitalisierter
    F&E, sonst dieselben Formeln wie im Basisjahr. Verlustjahre zählen mit Steuersatz 0."""
    years = []
    for i, block in enumerate(statements["blocks"]):
        rd_net = intangible_net(statements, i)           # Forschung und (seit 2.8.0) Marketing
        try:
            base = fcff_from_statements(block["income"], block["cash"], rd_net, loss_without_tax=True)
            balance = block["balance_prev"]
            capital = (value(balance, "totalStockholdersEquity") + value(balance, "totalDebt")
                       - value(balance, "cashAndCashEquivalents") + intangible_asset(statements, i + 1))
        except ValuationError:
            break                                       # Wert fehlt: ältere Jahre nicht mehr verwenden
        years.append(PastYear(f"{block['income'].period_start:%m/%Y}–{block['income'].period_end:%m/%Y}",
                              base["after_tax_ebit_adjusted"], base["reinvestment_adjusted"], capital,
                              lease=value(balance, LEASE_FIELD, required=False)))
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


def group_tickers(db: Database, group: str) -> list[str]:
    """Unternehmen einer Vergleichsgruppe: ein Sektor oder (Modell 2.6.0) die Finanzdienstleister ohne Banken."""
    if group == NON_BANK_GROUP:
        return [t for t in get_tickers_in_sector(db, FINANCIAL_SERVICES_SECTOR)
                if is_non_bank_financial(t, industry_of(db, t))]
    if group in DIVIDEND_GROUPS:                      # Modell 2.7.0: REITs bzw. regulierte Versorger
        sector = "Real Estate" if group == DIVIDEND_GROUPS[0] else "Utilities"
        return [t for t in get_tickers_in_sector(db, sector) if dividend_group(sector, industry_of(db, t)) == group]
    return get_tickers_in_sector(db, group)


def sector_median_debt_ratio(db: Database, sector: str | None, day: datetime) -> tuple[float | None, int]:
    """Median der FK-Quoten aller S&P-500-Mitglieder des Sektors (bzw. der Vergleichsgruppe) am Stichtag. Rückgabe: (Median, Anzahl).
    Je Sektor und Stichtag nur einmal gerechnet (rund 80 Unternehmen × 3 Abfragen); der Zwischenspeicher gilt,
    bis das Programm neu startet – nach einem neuen Datenimport also den Container neu starten."""
    if not sector:
        return None, 0
    if (sector, day) not in _median_cache:
        members = members_at(get_index_changes(db), day)
        peers = [t for t in group_tickers(db, sector) if t in members]
        ratios = [r for t in peers if (r := cached_debt_ratio(db, t, day)) is not None]
        _median_cache[(sector, day)] = (statistics.median(ratios), len(ratios)) if ratios else (None, 0)
    return _median_cache[(sector, day)]


_debt_ratio_cache: dict[tuple[str, datetime], float | None] = {}


def cached_debt_ratio(db: Database, ticker: str, day: datetime) -> float | None:
    """market_debt_ratio mit Zwischenspeicher: FK-Quote und Bottom-up-Beta brauchen dieselben Werte."""
    if (ticker, day) not in _debt_ratio_cache:
        _debt_ratio_cache[(ticker, day)] = market_debt_ratio(db, ticker, day)
    return _debt_ratio_cache[(ticker, day)]


def market_cash_ratio(db: Database, ticker: str, day: datetime) -> float | None:
    """Kasse und kurzfristige Wertpapiere ÷ (Börsenwert + Schulden) zum Stichtag (für das kassenbereinigte Beta,
    Modell 2.8.0); None, wenn Daten fehlen. Dieselben Quartale und Kurse wie market_debt_ratio."""
    income = known_quarters(db, ticker, "income_statement", day, count=1)
    balance = get_last_quarters(db, ticker, "balance_sheet", income[0]["period_end"], count=1) if income else []
    price = get_price_on_or_before(db, ticker, day)
    if not balance or not income or price is None or (day - price["date"]).days > MAX_PRICE_AGE_DAYS:
        return None
    data, shares = balance[0]["data"], income[0]["data"].get("weightedAverageShsOutDil")
    debt = data.get("totalDebt")
    cash = data.get("cashAndShortTermInvestments")
    if cash is None:
        cash = (data.get("cashAndCashEquivalents") or 0) + (data.get("shortTermInvestments") or 0)
    if debt is None or not shares:
        return None
    total = price["close"] * shares + debt
    return cash / total if total > 0 else None


_cash_ratio_cache: dict[tuple[str, datetime], float | None] = {}


def cached_cash_ratio(db: Database, ticker: str, day: datetime) -> float | None:
    if (ticker, day) not in _cash_ratio_cache:
        _cash_ratio_cache[(ticker, day)] = market_cash_ratio(db, ticker, day)
    return _cash_ratio_cache[(ticker, day)]


# --------------------------------------------------------------------------- Bottom-up-Beta (Modell 2.3)

_returns_cache: dict[str, dict[int, float]] = {}
_industry_cache: dict[str, str | None] = {}
_peer_beta_cache: dict[tuple[str, datetime, bool, bool], tuple[float | None, int]] = {}
_sales_to_capital_cache: dict[tuple[str, datetime], tuple[float | None, int]] = {}


def all_monthly_returns(db: Database, ticker: str, day: datetime) -> dict[int, float]:
    """Monatsrenditen der gesamten Kurshistorie eines Tickers, je Ticker nur einmal geladen (der Verlauf braucht
    dieselben Kurse für 40 Stichtage). Kein Look-ahead: beta_from_returns verwendet nur Monate vor dem Stichtag."""
    if ticker not in _returns_cache:
        start, end = datetime(1900, 1, 1, tzinfo=day.tzinfo), datetime(2100, 1, 1, tzinfo=day.tzinfo)
        _returns_cache[ticker] = monthly_returns(month_end_closes(get_prices(db, ticker, start, end), end))
    return _returns_cache[ticker]


def industry_of(db: Database, ticker: str) -> str | None:
    if ticker not in _industry_cache:
        _industry_cache[ticker] = (get_company(db, ticker) or {}).get("industry")
    return _industry_cache[ticker]


def peer_betas(db: Database, tickers: list[str], day: datetime, financial: bool) -> list[float]:
    """Regressions-Beta je Vergleichsunternehmen; außer bei Banken um die Verschuldung bereinigt
    (Schulden ÷ Börsenwert am Stichtag, gesetzlicher Steuersatz) und seit 2.8.0 zusätzlich um die Kasse: Das Beta der
    operativen Geschäfte ist das unverschuldete Beta ÷ (1 − Kasse ÷ Unternehmenswert), weil Kasse kein Risiko trägt und
    das Beta der Aktie verdünnt (Damodaran). Unternehmen ohne Beta oder FK-Quote fallen weg, ebenso solche, deren Kasse
    fast den ganzen Unternehmenswert ausmacht (MAX_CASH_RATIO)."""
    market, tax = all_monthly_returns(db, MARKET_INDEX, day), marginal_tax_rate(day.year)
    betas = []
    for t in tickers:
        estimate = beta_from_returns(all_monthly_returns(db, t, day), market, day)
        if estimate is None:
            continue
        if financial:
            betas.append(estimate.beta)
            continue
        ratio = cached_debt_ratio(db, t, day)
        if ratio is not None and ratio < 1:
            unlevered = unlever(estimate.beta, ratio / (1 - ratio), tax)
            if CASH_CORRECTED_BETA:
                cash = cached_cash_ratio(db, t, day)
                if cash is not None:
                    if cash >= MAX_CASH_RATIO:
                        continue
                    unlevered /= 1 - max(cash, 0.0)
            betas.append(unlevered)
    return betas


def bottom_up_beta(db: Database, company: dict, day: datetime, financial: bool) -> tuple[float, int, str] | None:
    """Median der (außer bei Banken unverschuldeten) Betas der S&P-500-Mitglieder am Stichtag: zuerst derselben
    Branche, bei weniger als 5 Werten desselben Sektors. Rückgabe: (Median, Anzahl, Gruppe) oder None.
    Je Gruppe und Stichtag nur einmal gerechnet; gilt bis zum Neustart des Programms."""
    sector, industry = peer_group(company.get("sector"), company.get("ticker"), company.get("industry")), company.get("industry")
    if not sector:
        return None
    members = members_at(get_index_changes(db), day)
    sector_peers = [t for t in group_tickers(db, sector) if t in members]
    own_group = sector == NON_BANK_GROUP or sector in DIVIDEND_GROUPS
    groups = [(sector if own_group else f"Sektor {sector}", sector_peers)]
    if industry and sector != NON_BANK_GROUP:
        groups.insert(0, (f"Branche „{industry}“", [t for t in sector_peers if industry_of(db, t) == industry]))
    for label, tickers in groups:
        key = (label, day, financial, CASH_CORRECTED_BETA)
        if key not in _peer_beta_cache:
            betas = peer_betas(db, tickers, day, financial)
            _peer_beta_cache[key] = (peer_median(betas), len(betas))
        median, count = _peer_beta_cache[key]
        if median is not None:
            return median, count, label
    return None


def apply_bottom_up(db: Database, company: dict, day: datetime, m: dict, financial: bool,
                    debt_to_equity: float = 0.0) -> tuple[dict, list[str]]:
    """Ersetzt das eigene Beta in m durch das Bottom-up-Beta (Damodaran). Das eigene Beta bleibt im Rechenweg
    zum Vergleich stehen. Rückgabe: (Angaben für den Rechenweg, Hinweise)."""
    result = bottom_up_beta(db, company, day, financial)
    if result is None:
        return {}, ["Zu wenige Vergleichsunternehmen mit Beta – eigenes Beta statt Bottom-up-Beta"]
    median, count, group = result
    detail = {"own": m["beta"], "own_source": m["sources"]["beta"], "peer_median": median, "peers": count,
              "group": group, "financial": financial, "cash_corrected": CASH_CORRECTED_BETA and not financial}
    if financial:                                    # Banken: Schulden gehören zum Geschäft, keine Bereinigung
        m["beta"] = median
        m["sources"]["beta"] = f"Bottom-up: Median der Betas, {group} (n = {count})"
    else:
        tax = marginal_tax_rate(day.year)
        m["beta"] = relever(median, debt_to_equity, tax)
        detail.update(debt_to_equity=debt_to_equity, tax_rate=tax)
        m["sources"]["beta"] = (f"Bottom-up: Median der {'um Verschuldung und Kasse bereinigten' if CASH_CORRECTED_BETA else 'unverschuldeten'} "
                                f"Betas, {group} (n = {count}), mit eigener Verschuldung")
    m["sources"]["beta_own"] = f"{detail['own']:.3f} – {detail['own_source']}"
    return detail, []


def own_sales_to_capital(db: Database, ticker: str, day: datetime) -> float | None:
    """Umsatz ÷ eingesetztes Kapital eines Unternehmens, wie in der Bewertung: Umsatz der letzten vier Quartale,
    Kapital des Vorjahres (Eigenkapital + Schulden − Kasse + kapitalisierte F&E). None, wenn nicht positiv."""
    try:
        s = load_statements(db, ticker, day)
        b = s["balance_prev"]
        capital = (value(b, "totalStockholdersEquity") + value(b, "totalDebt") - value(b, "cashAndCashEquivalents")
                   + intangible_asset(s, 1))
        revenue = value(s["income"], "revenue")
    except (ValuationError, KeyError, ZeroDivisionError):
        return None
    return revenue / capital if capital > 0 and revenue > 0 else None


def industry_sales_to_capital(db: Database, company: dict, day: datetime) -> tuple[float, int, str] | None:
    """Modell 2.4: Median von Umsatz ÷ Kapital der S&P-500-Mitglieder derselben Branche am Stichtag (nur
    Unternehmen mit positivem Kapital). Bewusst kein Rückgriff auf den Sektor: Kapitalbedarf je Dollar Umsatz
    unterscheidet sich innerhalb eines Sektors stark (z. B. Großhändler gegen Pharmahersteller).
    Rückgabe: (Median, Anzahl, Gruppe) oder None bei weniger als 5 Werten."""
    sector, industry = company.get("sector"), company.get("industry")
    if not sector or not industry:
        return None
    key = (industry, day)
    if key not in _sales_to_capital_cache:
        members = members_at(get_index_changes(db), day)
        peers = [t for t in get_tickers_in_sector(db, sector)
                 if t in members and t != company.get("ticker") and industry_of(db, t) == industry]
        ratios = [r for r in (own_sales_to_capital(db, t, day) for t in peers) if r is not None]
        _sales_to_capital_cache[key] = (statistics.median(ratios) if len(ratios) >= BOTTOM_UP_MIN_PEERS else None,
                                        len(ratios))
    median, count = _sales_to_capital_cache[key]
    return (median, count, f"Branche „{industry}“") if median is not None else None


# --------------------------------------------------------------------------- Wachstumsunternehmen (Modell 2.7.0)

_growth_peer_cache: dict[tuple[str, str, datetime], tuple[float | None, int]] = {}


def own_ebit_margin(db: Database, ticker: str, day: datetime) -> float | None:
    """EBIT-Marge der letzten vier Quartale (wie in der Bewertung); None, wenn nicht bestimmbar."""
    try:
        income = load_statements(db, ticker, day)["income"]
        return value(income, "operatingIncome") / value(income, "revenue")
    except (ValuationError, KeyError, ZeroDivisionError):
        return None


def growth_peer_median(db: Database, company: dict, day: datetime, kind: str) -> tuple[float, int, str] | None:
    """Median von EBIT-Marge (kind="margin") bzw. Umsatz ÷ Kapital (kind="capital") der S&P-500-Mitglieder am Stichtag:
    zuerst derselben Branche, bei weniger als 5 Werten desselben Sektors (anders als beim Kapital-Ersatz in Modell 2.4:
    für Wachstumsunternehmen gibt es sonst in vielen Branchen keinen Wert). Das Unternehmen selbst zählt nicht mit.
    Rückgabe: (Median, Anzahl, Gruppe) oder None."""
    sector, industry = company.get("sector"), company.get("industry")
    if not sector:
        return None
    members = members_at(get_index_changes(db), day)
    sector_peers = [t for t in get_tickers_in_sector(db, sector) if t in members and t != company.get("ticker")]
    groups = [(f"Sektor {sector}", sector_peers)]
    if industry:
        groups.insert(0, (f"Branche „{industry}“", [t for t in sector_peers if industry_of(db, t) == industry]))
    measure = own_ebit_margin if kind == "margin" else own_sales_to_capital
    for label, tickers in groups:
        key = (kind, label + "|" + ",".join(sorted(tickers)), day)
        if key not in _growth_peer_cache:
            values = [v for v in (measure(db, t, day) for t in tickers) if v is not None]
            _growth_peer_cache[key] = (statistics.median(values) if len(values) >= BOTTOM_UP_MIN_PEERS else None,
                                       len(values))
        median, count = _growth_peer_cache[key]
        if median is not None:
            return median, count, label
    return None


def sustained_revenue_growth(figures: list[tuple[float, float]]) -> float | None:
    """Nachhaltiges Umsatzwachstum p. a.: das kleinere der Wachstumsraten über drei und über fünf Jahre (Jahresblöcke
    aus vier Quartalen, neuestes zuerst). Das Minimum schließt Erholungen nach einem Einbruch (Corona) und Preisschübe
    der letzten Jahre aus: Sie wachsen über drei Jahre stark, über fünf Jahre aber nicht. None bei weniger als 6 Jahren."""
    if len(figures) < 6:
        return None
    return min((figures[0][0] / figures[n][0]) ** (1 / n) - 1 for n in (3, 5))


# --------------------------------------------------------------------------- FCFF und FCFE


def known_source(quarter: dict) -> str:
    """Quellenangabe: letztes verwendetes Quartal und seit wann es bekannt war."""
    rule = "eingereicht" if known_at(quarter) == quarter.get("filing_date") else "Ersatzregel 45 Tage:"
    return f"Quartal bis {quarter['period_end']:%d.%m.%Y}, {rule} {known_at(quarter):%d.%m.%Y}"


def normalization_source(past_years: list[PastYear], span: int = NORMALIZATION_YEARS) -> str:
    if len(past_years) < MIN_NORMALIZATION_YEARS:
        return "nicht normalisiert (zu wenige Jahre)"
    used = past_years[:span]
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
    beta_detail = {}
    if beta is None:                                  # nicht manuell vorgegeben: Bottom-up-Beta (Modell 2.3)
        beta_detail, beta_notes = apply_bottom_up(db, company, day, m, financial=False,
                                                  debt_to_equity=debt / market_cap if market_cap > 0 else 0.0)
        notes += beta_notes
    if debt_ratio_stable is not None:
        debt_ratio_source = "manuell vorgegeben"
    else:
        sector = peer_group(company.get("sector"), ticker, company.get("industry"))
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
    rd, life, mk, mk_life = s["rd_by_year"], s["rd_life"], s["mk_by_year"], s["mk_life"]
    past_years = fcff_past_years(s)
    if len(past_years) < MIN_NORMALIZATION_YEARS:
        notes.append(f"Nur {len(past_years)} Jahr(e) Daten – Basisjahr nicht normalisiert")
    if rd[0] > 0 and len(rd) <= life:
        notes.append(f"F&E-Aufwand nur für {len(rd)} Jahr(e) vorhanden – kapitalisierte Forschung unterschätzt")
    capital_prev = (value(balance_prev, "totalStockholdersEquity") + value(balance_prev, "totalDebt")
                    - value(balance_prev, "cashAndCashEquivalents") + intangible_asset(s, 1))
    sales_to_capital, sales_to_capital_source = None, None
    if capital_prev <= 0:                             # Modell 2.4: Kapital in der Bilanz unbrauchbar
        peers = industry_sales_to_capital(db, company, day)
        if peers is not None:
            sales_to_capital = peers[0]
            sales_to_capital_source = f"Median Umsatz ÷ Kapital, {peers[2]} (n = {peers[1]})"
    figures = s["years"]
    sensitivity = revenue_sensitivity(revenue_growth(figures), market_revenue_growth(db, day))
    cycle, cycle_margin = assess_cycle([ebit / revenue for revenue, ebit in figures], sensitivity), None
    current_margin = value(income, "operatingIncome") / value(income, "revenue")
    if cycle is not None and (cycle.cyclical or temporary_loss(cycle, current_margin)):  # Modell 2.5: normales Jahr
        cycle_margin = cycle.median_margin
        notes.append(cycle_note(cycle, current_margin))
    cagr = sustained_revenue_growth(figures)
    target_margin = growth_capital = growth_source = None
    if cagr is not None and cagr > GROWTH_TRIGGER and cycle_margin is None:   # zyklische Firmen: nicht nachhaltig    # Modell 2.7.0: Wachstumsunternehmen, Branchenwerte holen
        margin_peers = growth_peer_median(db, company, day, "margin")
        capital_peers = growth_peer_median(db, company, day, "capital")
        if margin_peers and capital_peers:
            target_margin, growth_capital = margin_peers[0], capital_peers[0]
            growth_source = (f"Umsatzwachstum (Minimum aus 3 und 5 Jahren) {cagr:.1%}; Zielmarge {target_margin:.1%} "
                             f"({margin_peers[2]}, n = {margin_peers[1]}); Umsatz ÷ Kapital {growth_capital:.2f} "
                             f"({capital_peers[2]}, n = {capital_peers[1]})")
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
        mk_expense=mk[0],
        mk_amortization=research_asset(mk, mk_life)[1],
        mk_asset_prev=research_asset(mk[1:], mk_life)[0],
        mk_life=mk_life,
        stable_growth_is_rf=True,
        glide_cost_of_capital=True,
        roc_cap_on_stable_wacc=True,
        sales_to_capital=sales_to_capital,
        cycle_margin=cycle_margin,
        return_floor=True,
        past_years=past_years,
        lease_liabilities=value(balance_prev, LEASE_FIELD, required=False),
        cap_reinvestment=True,
        industry=company.get("industry"),
        growth_model=True, revenue_cagr=cagr, target_margin=target_margin, growth_sales_to_capital=growth_capital,
        minority_interest=value(balance, "minorityInterest", required=False),
        preferred_stock=value(balance, "preferredStock", required=False),
    )
    table = [RatingClass(c["min_icr"], c["rating"], c["spread"]) for c in icr["classes"]]
    sources = {"base_period": f"{income.period_start:%m/%Y}–{income.period_end:%m/%Y}", **m["sources"],
               "icr_table": f"Damodaran {icr['year']}", "debt_ratio_stable": debt_ratio_source,
               "known": known_source(s["last_income_quarter"]),
               "marginal_tax_rate": f"US-Körperschaftsteuer (Bund) {day.year}",
               "rd": f"F&E-Aufwand aus {len(rd)} Jahren, Nutzungsdauer {life} Jahre",
               "rd_life": s["rd_life_source"],
               "mk": (f"Marketingaufwand aus {len(mk)} Jahren, Nutzungsdauer {mk_life} Jahre (eigene Annahme)"
                      if mk[0] > 0 else "Marketing wird bei FMP nicht getrennt ausgewiesen (steckt in den Verwaltungskosten)"),
               "lease": "Quartal ein Jahr vor dem letzten; in den Schulden enthalten",
               "normalization": normalization_source(past_years, CYCLE_YEARS if cycle_margin is not None
                                                     else NORMALIZATION_YEARS)}
    if sales_to_capital_source:
        sources["sales_to_capital"] = sales_to_capital_source
    if growth_source:
        sources["growth"] = growth_source
    if cycle is not None:
        sens = cycle.sensitivity
        sources["cycle"] = ((f"Umsatz-Beta {sens.beta:.2f}, Korrelation {sens.correlation:.2f} über {sens.years} Jahre"
                             .replace(".", ",") if sens else "Umsatz-Beta nicht bestimmbar")
                            + f"; operative Marge {len(cycle.margins)} Jahre: Median {pct_de(cycle.median_margin)} – "
                            + ("zyklisch" if cycle.cyclical else "vorübergehender Verlust"
                               if cycle_margin is not None else "nicht zyklisch"))
    return CollectedInputs("FCFF", inputs, table, sources, notes, beta_detail)


def collect_fcfe_inputs(db: Database, ticker: str, day: datetime, company: dict,
                        beta: float | None) -> CollectedInputs:
    s = load_statements(db, ticker, day)
    m = load_market(db, ticker, day, company, beta)
    cash = s["cash"]
    past_years = fcfe_past_years(s)
    notes = ([f"Nur {len(past_years)} Jahr(e) Daten – Basisjahr nicht normalisiert"]
             if len(past_years) < MIN_NORMALIZATION_YEARS else [])
    beta_detail = {}
    dividend = dividend_group(company.get("sector"), company.get("industry")) is not None
    shares = value(s["last_income_quarter"], "weightedAverageShsOutDil")
    if beta is None:                                  # nicht manuell vorgegeben: Bottom-up-Beta (Modell 2.3)
        # Banken: Schulden gehören zum Geschäft, keine Bereinigung. REITs und Versorger (Modell 2.7.0): die Betas der
        # Vergleichsgruppe werden um die Verschuldung bereinigt und mit der eigenen wieder aufgesetzt.
        market_cap = m["share_price"] * shares
        debt_to_equity = value(s["balance"], "totalDebt") / market_cap if dividend and market_cap > 0 else 0.0
        beta_detail, beta_notes = apply_bottom_up(db, company, day, m, financial=not dividend,
                                                  debt_to_equity=debt_to_equity)
        notes += beta_notes
    inputs = FcfeInputs(
        ticker=ticker,
        sector=company.get("sector"),
        net_income=value(s["income"], "netIncome"),
        net_income_prev=value(s["income_prev"], "netIncome"),
        equity_prev=value(s["balance_prev"], "totalStockholdersEquity"),
        dividends_paid=-value(cash, "dividendsPaid", required=False),   # FMP negativ -> Abfluss positiv
        net_share_repurchases=net_share_repurchases(cash),
        share_price=m["share_price"],
        diluted_shares=shares,
        beta=m["beta"],
        risk_free_rate=m["risk_free_rate"],
        equity_risk_premium=m["equity_risk_premium"],
        past_years=past_years,
        return_floor=True,
        cap_reinvestment=True,
        company_type="Dividend" if dividend else "Financial",
        normalize_loss=True,
        stable_growth_is_rf=True,
        glide_cost_of_capital=True,
    )
    sources = {"base_period": f"{s['income'].period_start:%m/%Y}–{s['income'].period_end:%m/%Y}",
               **m["sources"], "known": known_source(s["last_income_quarter"]),
               "normalization": normalization_source(past_years)}
    return CollectedInputs("FCFE", inputs, None, sources, notes, beta_detail)


# --------------------------------------------------------------------------- Einstieg


def collect_inputs(db: Database, ticker: str, day: datetime, beta: float | None = None,
                   debt_ratio_stable: float | None = None) -> CollectedInputs:
    """Wählt den Pfad nach dem Sektor (WI Kap. 4) und sammelt die passenden Rohdaten."""
    company = get_company(db, ticker) or {}
    if uses_equity_path(company.get("sector"), ticker, company.get("industry")):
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