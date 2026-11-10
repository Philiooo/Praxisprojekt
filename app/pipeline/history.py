"""Auswertungen über viele Stichtage bzw. viele Unternehmen – für die Seiten „Verlauf“ und „Branche“.

Stichtagsregel Verlauf: Bewertet wird jeweils 45 Tage nach jedem Quartalsende. Bis dahin sind die Quartalszahlen
in der Regel veröffentlicht (10-Q-Frist für große Unternehmen: 40 Tage). So nutzt jede Bewertung nur Zahlen,
die am Stichtag schon bekannt waren.
Die Läufe werden wie jede Bewertung gespeichert (append-only), aber mit series = "verlauf" gekennzeichnet.
Fehlende Stichtage werden nachgerechnet, vorhandene nicht noch einmal.
"""

from collections.abc import Callable
from datetime import datetime, timedelta

from pymongo.database import Database

from app.db.repository import get_all_quarters, get_company, get_index_changes, get_prices, get_tickers_in_sector
from app.db.schema import COMPUTED_INPUTS, DCF_RESULTS, RAW_DATA
from app.domain.index_membership import members_at
from app.domain.valuation import MODEL_VERSION, REPORT_DELAY_DAYS, ValuationError, classify, shareholder_payout
from app.pipeline.inputs import fcff_from_statements, load_statements, market_debt_ratio, net_share_repurchases, value
from app.pipeline.run import run_valuation

SERIES = "verlauf"
REPORT_DELAY = timedelta(days=REPORT_DELAY_DAYS)   # dieselbe Regel wie in der Bewertung (inputs.reported_until)


# --------------------------------------------------------------------------- Verlauf: Bewertung je Quartal


def history_dates(db: Database, ticker: str, until: datetime, years: int = 10) -> list[datetime]:
    """Ein Stichtag je Quartal der letzten `years` Jahre (Quartalsende + 45 Tage, nicht nach `until`)."""
    start = until - timedelta(days=365 * years)
    ends = [q["period_end"] for q in get_all_quarters(db, ticker, "income_statement")]
    return [end + REPORT_DELAY for end in ends if start <= end + REPORT_DELAY <= until]


def missing_dates(db: Database, ticker: str, dates: list[datetime]) -> list[datetime]:
    """Stichtage, für die mit der aktuellen Modellversion noch keine Bewertung gespeichert ist."""
    done = set(db[DCF_RESULTS].distinct("valuation_date", {"ticker": ticker, "series": SERIES,
                                                           "model_version": MODEL_VERSION}))
    return [day for day in dates if day not in done]


def run_history(db: Database, ticker: str, dates: list[datetime],
                on_progress: Callable[[int, int], None] | None = None) -> dict[datetime, str]:
    """Bewertet alle übergebenen Stichtage und speichert sie. Rückgabe: {Stichtag: Grund} der nicht bewertbaren."""
    errors = {}
    for number, day in enumerate(dates, 1):
        try:
            run_valuation(db, ticker, day, series=SERIES)
        except (ValuationError, ZeroDivisionError) as exc:
            errors[day] = str(exc)
        if on_progress:
            on_progress(number, len(dates))
    return errors


def load_history(db: Database, ticker: str) -> list[dict]:
    """Je Stichtag die neueste gespeicherte Bewertung der Reihe – mit den Kennzahlen für die Detailanzeige."""
    query = {"ticker": ticker, "series": SERIES, "model_version": MODEL_VERSION}
    fields = {"_id": 0, "run_id": 1, "valuation_date": 1, "intrinsic_value": 1, "market_price": 1, "path": 1,
              "terminal": 1, "investment_signal": 1}
    latest = {}
    for result in db[DCF_RESULTS].find(query, fields).sort("created_at", 1):
        latest[result["valuation_date"]] = result          # spätere Läufe ersetzen frühere desselben Stichtags
    run_ids = [r["run_id"] for r in latest.values()]
    computed = {d["run_id"]: d["values"] for d in
                db[COMPUTED_INPUTS].find({"run_id": {"$in": run_ids}}, {"_id": 0, "run_id": 1, "values": 1})}
    raw = {d["run_id"]: d["inputs"] for d in
           db[RAW_DATA].find({"run_id": {"$in": run_ids}}, {"_id": 0, "run_id": 1, "inputs": 1})}
    rows = []
    for day, r in sorted(latest.items()):
        c, x = computed.get(r["run_id"], {}), raw.get(r["run_id"], {})
        rows.append({
            "date": day, "fair_value": r["intrinsic_value"], "price": r["market_price"], "path": r["path"],
            "discount_rate": c.get("wacc", c.get("cost_of_equity")), "beta": x.get("beta"),
            "risk_free_rate": x.get("risk_free_rate"), "cash_flow": c.get("fcff", c.get("fcfe")),
            "growth": c.get("g_start"), "terminal_share": r["terminal"]["share_of_value"],
            "signal": r["investment_signal"], "run_id": r["run_id"],
        })
    return rows


def price_series(db: Database, ticker: str, start: datetime, end: datetime) -> list[dict]:
    """Tägliche Schlusskurse für das Diagramm."""
    return get_prices(db, ticker, start, end)


def backtest(rows: list[dict], prices: list[dict]) -> list[dict]:
    """Rückblick: Was sagte das Modell am Stichtag, und wie hat sich der Kurs im Jahr danach entwickelt?
    Nur Stichtage, nach denen schon ein volles Jahr Kurse vorliegt."""
    if not prices:
        return []
    points = []
    for row in rows:
        later = row["date"] + timedelta(days=365)
        after = [p["close"] for p in prices if p["date"] <= later]
        if prices[-1]["date"] < later or not after or row["fair_value"] <= 0:
            continue
        points.append({"date": row["date"], "model": row["fair_value"] / row["price"] - 1,
                       "next_year": after[-1] / row["price"] - 1})
    return points


# --------------------------------------------------------------------------- Branche: Kennzahlen aller Peers


def peer_metrics(db: Database, sector: str | None, day: datetime) -> list[dict]:
    """Kennzahlen aller S&P-500-Mitglieder eines Sektors am Stichtag (letzte 12 Monate, gleiche Formeln wie
    in der Bewertung). Unternehmen mit fehlenden Daten werden ausgelassen.
    Nicht-Finanzwerte: x = EBIT-Marge, y = FCFF in % vom Umsatz. Finanzwerte: x = ROE, y = Ausschüttungsquote."""
    if not sector:
        return []
    financial = classify(sector, None, None, None) == "Financial"
    members = members_at(get_index_changes(db), day)
    rows = []
    for ticker in get_tickers_in_sector(db, sector):
        if ticker not in members:
            continue
        try:
            s = load_statements(db, ticker, day)
            inc, inc_prev, cf, bal_prev = s["income"], s["income_prev"], s["cash"], s["balance_prev"]
            name = (get_company(db, ticker) or {}).get("name") or ticker
            if financial:
                net_income, equity_prev = value(inc, "netIncome"), value(bal_prev, "totalStockholdersEquity")
                payout = shareholder_payout(-value(cf, "dividendsPaid", required=False), net_share_repurchases(cf))
                prev = value(inc_prev, "netIncome")
                rows.append({"ticker": ticker, "name": name,
                             "x": net_income / equity_prev if equity_prev > 0 else None,        # ROE
                             "y": payout / net_income if net_income > 0 else None,             # Ausschüttungsquote
                             "growth": net_income / prev - 1 if prev > 0 else None,
                             "debt_ratio": None, "roc": None, "size": net_income})
            else:
                revenue, ebit = value(inc, "revenue"), value(inc, "operatingIncome")
                if revenue <= 0:
                    continue
                base = fcff_from_statements(inc, cf)          # gleiche Formel wie in der Bewertung
                after_tax = base["after_tax_ebit"]
                invested = (value(bal_prev, "totalStockholdersEquity") + value(bal_prev, "totalDebt")
                            - value(bal_prev, "cashAndCashEquivalents"))
                prev = value(inc_prev, "revenue")
                rows.append({"ticker": ticker, "name": name,
                             "x": ebit / revenue,                                               # EBIT-Marge
                             "y": base["fcff"] / revenue,                                       # FCFF-Marge
                             "roc": after_tax / invested if invested > 0 else None,
                             "growth": revenue / prev - 1 if prev > 0 else None,
                             "debt_ratio": market_debt_ratio(db, ticker, day),
                             "size": revenue})
        except (ValuationError, ZeroDivisionError):
            continue
    return rows