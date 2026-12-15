"""Auswertungen über viele Stichtage bzw. viele Unternehmen – für die Seiten „Verlauf“ und „Branche“.

Stichtagsregel Verlauf: Bewertet wird jeweils an dem Tag, an dem ein Quartalsbericht bei der SEC eingereicht
wurde (inputs.known_at). So nutzt jede Bewertung genau die Zahlen, die an diesem Tag neu bekannt wurden.
Die Läufe werden wie jede Bewertung gespeichert (append-only), aber mit series = "verlauf" gekennzeichnet.
Fehlende Stichtage werden nachgerechnet, vorhandene nicht noch einmal.
"""

from collections.abc import Callable
from datetime import datetime, timedelta

from pymongo.database import Database

from app.db.repository import get_all_quarters, get_company, get_index_changes, get_prices
from app.db.schema import COMPUTED_INPUTS, DCF_RESULTS, RAW_DATA
from app.domain.index_membership import members_at
from app.domain.valuation import (DIVIDEND_GROUPS, FINANCIAL_SECTORS, MODEL_VERSION, ValuationError,
                                  shareholder_payout)
from app.pipeline.inputs import (fcff_from_statements, fcff_past_years, group_tickers, known_at, load_statements,
                                 market_debt_ratio, net_share_repurchases, value)
from app.pipeline.run import run_valuation

SERIES = "verlauf"


# --------------------------------------------------------------------------- Verlauf: Bewertung je Quartal


def history_dates(db: Database, ticker: str, until: datetime, years: int = 10) -> list[datetime]:
    """Ein Stichtag je Quartal der letzten `years` Jahre: der Tag, an dem der Bericht bekannt wurde
    (Einreichungsdatum, nicht nach `until`)."""
    start = until - timedelta(days=365 * years)
    days = sorted({known_at(q) for q in get_all_quarters(db, ticker, "income_statement")})
    return [day for day in days if start <= day <= until]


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


def backtest(rows: list[dict], prices: list[dict], market: list[dict] | None = None) -> list[dict]:
    """Rückblick: Was sagte das Modell am Stichtag, und wie hat sich der Kurs im Jahr danach entwickelt?
    Nur Stichtage, nach denen schon ein volles Jahr Kurse vorliegt.
    market (Kurse des S&P 500): Dann zusätzlich die Marktrendite im selben Jahr und die Mehrrendite der Aktie
    ("excess" = Aktie − Markt). Erst sie zeigt, ob die Aktie besser lief als der Markt."""
    if not prices:
        return []
    points = []
    for row in rows:
        later = row["date"] + timedelta(days=365)
        after = [p["close"] for p in prices if p["date"] <= later]
        if prices[-1]["date"] < later or not after or row["fair_value"] <= 0:
            continue
        point = {"date": row["date"], "model": row["fair_value"] / row["price"] - 1,
                 "next_year": after[-1] / row["price"] - 1}
        if market is not None:
            start = [p["close"] for p in market if p["date"] <= row["date"]]
            end = [p["close"] for p in market if p["date"] <= later]
            if not start or not end:
                continue
            point["market"] = end[-1] / start[-1] - 1
            point["excess"] = point["next_year"] - point["market"]
        points.append(point)
    return points


# --------------------------------------------------------------------------- Branche: Kennzahlen aller Peers


def peer_metrics(db: Database, sector: str | None, day: datetime) -> list[dict]:
    """Kennzahlen aller S&P-500-Mitglieder eines Sektors am Stichtag (letzte 12 Monate, gleiche Formeln wie
    in der Bewertung). Unternehmen mit fehlenden Daten werden ausgelassen.
    Nicht-Finanzwerte: x = EBIT-Marge, y = FCFF in % vom Umsatz. Finanzwerte: x = ROE, y = Ausschüttungsquote."""
    if not sector:
        return []
    financial = sector.strip().lower() in FINANCIAL_SECTORS or sector in DIVIDEND_GROUPS     # Gruppen mit Eigenkapitalpfad
    members = members_at(get_index_changes(db), day)
    rows = []
    for ticker in group_tickers(db, sector):         # Sektor bzw. Gruppe der Nicht-Banken (Modell 2.6.0)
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
                years = fcff_past_years(s)                    # [0] = Basisjahr mit kapitalisierter F&E
                if not years:
                    continue
                year = years[0]
                prev = value(inc_prev, "revenue")
                rows.append({"ticker": ticker, "name": name,
                             "x": ebit / revenue,                                               # EBIT-Marge
                             "y": base["fcff"] / revenue,                                       # FCFF-Marge
                             "roc": year.earnings / year.capital if year.capital > 0 else None,
                             "growth": revenue / prev - 1 if prev > 0 else None,
                             "debt_ratio": market_debt_ratio(db, ticker, day),
                             "size": revenue})
        except (ValuationError, ZeroDivisionError):
            continue
    return rows