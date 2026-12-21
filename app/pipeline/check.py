"""Daten für den Investment-Check: Kennzahlen je Geschäftsjahr und Branchenvergleich.

Stichtagsregel wie in der Bewertung: Es zählen nur Quartale, die am Stichtag bekannt waren (known_at).
Die letzte Spalte sind die letzten vier bekannten Quartale (TTM). Die Kapitalrendite enthält wie in der Bewertung
die kapitalisierte Forschung und Entwicklung und (Modell 2.8.0) das kapitalisierte Marketing.
"""

import statistics
from datetime import datetime, timedelta

from pymongo.database import Database

from app.db.repository import get_all_quarters
from app.domain.fiscal_year import all_fiscal_years, combine_quarters
from app.domain.valuation import ValuationError, research_asset, shareholder_payout
from app.domain.valuation import MARKETING_LIFE_YEARS
from app.pipeline.inputs import (MARKETING_FIELD, RD_FIELD, company_rd_life, marketing_series, fcff_from_statements, fcff_past_years,
                                 known_at, load_statements, net_share_repurchases, value)

YEARS = 10
FILING_WINDOW = timedelta(days=75)      # so lange nach Geschäftsjahresende ist der Jahresbericht eingereicht


def yearly_figures(db: Database, ticker: str, day: datetime, financial: bool) -> list[dict]:
    """Je Geschäftsjahr (die letzten 10, die am Stichtag bekannt waren) plus TTM:
    Umsatz, Cashflow (FCFF; bei Finanzwerten Jahresüberschuss), Rendite, Kasse, Schulden, Ausschüttung."""
    income_q = [q for q in get_all_quarters(db, ticker, "income_statement") if known_at(q) <= day]
    if len(income_q) < 4:
        return []
    last_end = income_q[-1]["period_end"]               # Cashflow und Bilanz stehen im selben Bericht wie die GuV
    cash_q = [q for q in get_all_quarters(db, ticker, "cash_flow_statement") if q["period_end"] <= last_end]
    balance = [q for q in get_all_quarters(db, ticker, "balance_sheet") if q["period_end"] <= last_end]
    if len(cash_q) < 4:
        return []
    income_years, _ = all_fiscal_years(income_q)
    cash_by_end = {c.period_end: c for c in all_fiscal_years(cash_q)[0]}
    rd_years = [value(y, RD_FIELD, required=False) for y in income_years]          # chronologisch
    mk_years = [value(y, MARKETING_FIELD, required=False) for y in income_years]   # Modell 2.8.0
    life = company_rd_life(db, ticker)[0]                                          # Nutzungsdauer je Branche
    # (GuV, Cashflow, F&E-Aufwand je Jahr, Marketingaufwand je Jahr – neuestes zuerst)
    pairs = [(inc, cash_by_end[inc.period_end], rd_years[k::-1], marketing_series(mk_years[k::-1])) for k, inc in enumerate(income_years)
             if inc.period_end in cash_by_end][-YEARS:]
    pairs.append((combine_quarters(income_q[-4:], "TTM"), combine_quarters(cash_q[-4:], "TTM"), None, None))
    try:                                                # TTM: dieselbe Kapitalrendite wie in der Bewertung
        base_year = fcff_past_years(load_statements(db, ticker, day))[0]
    except (ValuationError, IndexError):
        base_year = None

    def balance_at(end: datetime) -> dict | None:
        before = [q for q in balance if q["period_end"] <= end]
        return max(before, key=lambda q: q["period_end"])["data"] if before else None

    rows = []
    for inc, cf, rd, mk in pairs:
        b, b_prev = balance_at(inc.period_end), balance_at(inc.period_end - timedelta(days=360))
        if b is None:
            continue
        net_income, revenue = value(inc, "netIncome"), value(inc, "revenue")
        try:                                         # Verlustjahre mit Steuersatz 0 statt Lücke (wie in der
            base = fcff_from_statements(inc, cf, loss_without_tax=True)    # Normalisierung): FCFF wird negativ
        except ValuationError:                       # z. B. fehlender Wert: kein FCFF für dieses Jahr
            base = None
        capital = {}                                 # Bausteine des eingesetzten Kapitals (für die Ausreißer-Kästen)
        earnings = invested = None
        if rd is None:                               # TTM
            roc = base_year.earnings / base_year.capital if base_year and base_year.capital > 0 else None
        elif base and b_prev:                        # Geschäftsjahr: F&E kapitalisieren wie in der Bewertung
            capital = {"equity": b_prev["totalStockholdersEquity"], "debt": b_prev.get("totalDebt", 0),
                       "cash": b_prev.get("cashAndCashEquivalents", 0), "research": research_asset(rd[1:], life)[0],
                       "marketing": research_asset(mk[1:], MARKETING_LIFE_YEARS)[0]}
            invested = (capital["equity"] + capital["debt"] - capital["cash"] + capital["research"]
                        + capital["marketing"])
            earnings = (base["after_tax_ebit"] + rd[0] - research_asset(rd, life)[1]
                        + mk[0] - research_asset(mk, MARKETING_LIFE_YEARS)[1])
            roc = earnings / invested if invested > 0 else None
        else:
            roc = None
        equity_prev = b_prev["totalStockholdersEquity"] if b_prev else None
        rows.append({
            "label": "TTM " + f"{inc.period_end:%m/%y}" if inc.label == "TTM" else inc.label.removeprefix("GJ "),
            "period_end": inc.period_end,
            "revenue": revenue,
            "cash": net_income if financial else (base["fcff"] if base else None),
            "net_income": net_income,
            "ebit_margin": value(inc, "operatingIncome") / revenue if revenue else None,
            # Bausteine des FCFF (Vorzeichen wie in der Formel: Ausgabe/Zunahme positiv) – für die Ausreißer-Kästen
            "ebit": value(inc, "operatingIncome"),
            "taxes": value(inc, "operatingIncome") - base["after_tax_ebit"] if base else None,
            "capex": -value(cf, "capitalExpenditure", required=False),
            "depreciation": value(inc, "depreciationAndAmortization", required=False),
            "delta_wc": -value(cf, "changeInWorkingCapital", required=False),
            "roc": roc,
            "roc_earnings": earnings,
            "roc_capital": invested,
            "capital": capital,
            "equity_prev": equity_prev,
            "roe": net_income / equity_prev if equity_prev and equity_prev > 0 else None,
            "cash_assets": (b.get("cashAndCashEquivalents", 0) + b.get("shortTermInvestments", 0)
                            + b.get("longTermInvestments", 0)),
            "debt": b.get("totalDebt", 0),
            "dividends": -value(cf, "dividendsPaid", required=False),
            "buybacks": net_share_repurchases(cf),
        })
    for r in rows:
        r["payout"] = shareholder_payout(r["dividends"], r["buybacks"])
    return rows


def cost_by_year(rows: list[dict], history: list[dict]) -> list[float | None]:
    """Kapitalkosten (WACC bzw. Eigenkapitalkosten) je Geschäftsjahr aus den gespeicherten Quartalsbewertungen:
    die Bewertung, die zum Veröffentlichungszeitpunkt des Jahresabschlusses gerechnet wurde."""
    result = []
    for r in rows:
        before = [h for h in history if h["date"] <= r["period_end"] + FILING_WINDOW]
        result.append(before[-1]["discount_rate"] if before else None)
    return result


def peer_rows(financial: bool) -> list[tuple[str, str, bool]]:
    """Kennzahlen des Branchenvergleichs: (Schlüssel, Bezeichnung, höher ist besser)."""
    rows = [("x", "Eigenkapitalrendite (ROE)" if financial else "EBIT-Marge", True),
            ("y", "Ausschüttungsquote" if financial else "FCFF in % vom Umsatz", True),
            ("growth", "Wachstum", True)]
    if not financial:
        rows += [("roc", "Kapitalrendite (ROC)", True), ("debt_ratio", "Fremdkapitalquote", False)]
    return rows


def peer_score(peers: list[dict], ticker: str, rows: list[tuple[str, str, bool]]) -> tuple[int, int]:
    """In wie vielen Kennzahlen ist das Unternehmen besser als der Median der Branche? Rückgabe: (besser, gesamt)."""
    me = next((p for p in peers if p["ticker"] == ticker), None)
    if me is None:
        return 0, 0
    better = total = 0
    for key, _, high_is_good in rows:
        values = [p[key] for p in peers if p.get(key) is not None]
        if me.get(key) is None or len(values) < 5:
            continue
        total += 1
        better += (me[key] > statistics.median(values)) == high_is_good
    return better, total