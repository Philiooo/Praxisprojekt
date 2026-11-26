"""Bewertungsübersicht: alle Mitglieder des S&P 500 an einem frei wählbaren Stichtag bewerten und nach der
Abweichung zwischen fairem Wert und Kurs einteilen.

- Dasselbe Modell wie im Investment-Check, ohne eigene Vorgaben (Beta und FK-Quote automatisch).
- Gespeichert wie jede Bewertung, gekennzeichnet mit series = "uebersicht". Wird derselbe Stichtag noch einmal
  gewählt, werden nur fehlende Unternehmen gerechnet; nach einer neuen Modellversion alle neu.
- Einteilung mit denselben Grenzen wie die Indikation des Modells (±20 %, WI Tab. 6.3). Die Übersicht sagt nur,
  wie das Modell den Kurs am Stichtag einordnet, nicht ob sich die Aktie danach besser entwickelt (README 5.5).
"""

from collections.abc import Callable
from datetime import datetime

from pymongo.database import Database

from app.db.repository import get_index_changes
from app.db.schema import COMPANIES, DCF_RESULTS
from app.domain.index_membership import members_at
from app.domain.valuation import MODEL_VERSION, SIGNAL_THRESHOLD, ValuationError
from app.pipeline.run import run_valuation

SERIES = "uebersicht"
UNDER, SLIGHTLY_UNDER, SLIGHTLY_OVER, OVER = ("unterbewertet", "leicht unterbewertet", "leicht überbewertet",
                                              "überbewertet")


def group_of(difference: float) -> str:
    """Abweichung (fairer Wert ÷ Kurs − 1) -> Gruppe. Grenzen wie investment_signal (WI Tab. 6.3)."""
    if difference >= SIGNAL_THRESHOLD:
        return UNDER
    if difference >= 0:
        return SLIGHTLY_UNDER
    if difference >= -SIGNAL_THRESHOLD:
        return SLIGHTLY_OVER
    return OVER


def members(db: Database, day: datetime) -> list[str]:
    return sorted(members_at(get_index_changes(db), day))


def done_tickers(db: Database, day: datetime) -> set[str]:
    """Unternehmen, die zu diesem Stichtag mit der aktuellen Modellversion schon bewertet sind."""
    return set(db[DCF_RESULTS].distinct("ticker", {"series": SERIES, "valuation_date": day,
                                                   "model_version": MODEL_VERSION}))


def screen(db: Database, day: datetime,
           progress: Callable[[int, int], None] | None = None) -> tuple[list[str], dict[str, str]]:
    """Bewertet alle Mitglieder am Stichtag, die noch fehlen. Rückgabe: (Mitglieder, nicht bewertbar: Grund)."""
    tickers = members(db, day)
    missing = [t for t in tickers if t not in done_tickers(db, day)]
    errors = {}
    for number, ticker in enumerate(missing, 1):
        try:
            run_valuation(db, ticker, day, series=SERIES)
        except (ValuationError, ZeroDivisionError) as exc:
            errors[ticker] = str(exc) or type(exc).__name__
        if progress:
            progress(number, len(missing))
    return tickers, errors


def load_results(db: Database, day: datetime) -> list[dict]:
    """Je Unternehmen die letzte gespeicherte Bewertung dieses Stichtags mit Name, Sektor und Gruppe."""
    latest = {}
    for r in db[DCF_RESULTS].find({"series": SERIES, "valuation_date": day, "model_version": MODEL_VERSION},
                                  {"_id": 0, "ticker": 1, "path": 1, "intrinsic_value": 1, "market_price": 1,
                                   "difference_percent": 1}).sort("created_at", 1):
        latest[r["ticker"]] = r                               # spätere Läufe ersetzen frühere
    names = {c["ticker"]: c for c in db[COMPANIES].find({"ticker": {"$in": list(latest)}},
                                                        {"_id": 0, "ticker": 1, "name": 1, "sector": 1})}
    rows = []
    for ticker, r in latest.items():
        company = names.get(ticker, {})
        rows.append({**r, "name": company.get("name") or ticker, "sector": company.get("sector") or "–",
                     "group": group_of(r["difference_percent"])})
    return sorted(rows, key=lambda r: -r["difference_percent"])