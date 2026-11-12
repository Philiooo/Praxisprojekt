"""Daten für den Investment-Check: Kennzahlen je Geschäftsjahr und Branchenvergleich.

Stichtagsregel wie in der Bewertung: Es zählen nur Quartale, die am Stichtag veröffentlicht waren
(reported_until). Die letzte Spalte sind die letzten vier bekannten Quartale (TTM).
"""

import statistics
from datetime import datetime, timedelta

from pymongo.database import Database

from app.db.repository import get_all_quarters
from app.domain.fiscal_year import all_fiscal_years, combine_quarters
from app.domain.valuation import ValuationError, shareholder_payout
from app.pipeline.inputs import fcff_from_statements, net_share_repurchases, reported_until, value

YEARS = 10


def _known_years(db: Database, ticker: str, kind: str, known: datetime) -> tuple[list, list[dict]]:
    quarters = [q for q in get_all_quarters(db, ticker, kind) if q["period_end"] <= known]
    years, _ = all_fiscal_years(quarters)
    return years[-YEARS:], sorted(quarters, key=lambda q: q["period_end"])


def yearly_figures(db: Database, ticker: str, day: datetime, financial: bool) -> list[dict]:
    """Je Geschäftsjahr (die letzten 10, die am Stichtag bekannt waren) plus TTM:
    Umsatz, Cashflow (FCFF; bei Finanzwerten Jahresüberschuss), Rendite, Kasse, Schulden, Ausschüttung."""
    known = reported_until(day)
    income, income_q = _known_years(db, ticker, "income_statement", known)
    cash, cash_q = _known_years(db, ticker, "cash_flow_statement", known)
    balance = [q for q in get_all_quarters(db, ticker, "balance_sheet") if q["period_end"] <= known]
    if not income_q or len(income_q) < 4 or len(cash_q) < 4:
        return []
    cash_by_end = {c.period_end: c for c in cash}
    pairs = [(i, cash_by_end[i.period_end]) for i in income if i.period_end in cash_by_end]
    pairs.append((combine_quarters(income_q[-4:], "TTM"), combine_quarters(cash_q[-4:], "TTM")))

    def balance_at(end: datetime) -> dict | None:
        before = [q for q in balance if q["period_end"] <= end]
        return max(before, key=lambda q: q["period_end"])["data"] if before else None

    rows = []
    for inc, cf in pairs:
        b, b_prev = balance_at(inc.period_end), balance_at(inc.period_end - timedelta(days=360))
        if b is None:
            continue
        net_income, revenue = value(inc, "netIncome"), value(inc, "revenue")
        try:
            base = fcff_from_statements(inc, cf)
        except ValuationError:                       # z. B. Verlust vor Steuern: kein FCFF für dieses Jahr
            base = None
        invested = (b_prev["totalStockholdersEquity"] + b_prev.get("totalDebt", 0)
                    - b_prev.get("cashAndCashEquivalents", 0)) if b_prev else None
        equity_prev = b_prev["totalStockholdersEquity"] if b_prev else None
        rows.append({
            "label": "TTM " + f"{inc.period_end:%m/%y}" if inc.label == "TTM" else inc.label.removeprefix("GJ "),
            "period_end": inc.period_end,
            "revenue": revenue,
            "cash": net_income if financial else (base["fcff"] if base else None),
            "net_income": net_income,
            "ebit_margin": value(inc, "operatingIncome") / revenue if revenue else None,
            "roc": base["after_tax_ebit"] / invested if base and invested and invested > 0 else None,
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
        before = [h for h in history if h["date"] <= r["period_end"] + timedelta(days=46)]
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