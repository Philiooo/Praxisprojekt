"""Lesende Abfragen auf die Datenbank. Gibt Dokumente zurück, rechnet nicht."""

from datetime import datetime

from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database

from app.db.schema import COMPANIES, INDEX_CHANGES, MARKET_DATA, PRICES, STATEMENTS

def get_quarters_of_year(db: Database, ticker: str, statement_type: str, year: int) -> list[dict]:
    """Alle Quartale eines Geschäftsjahres, nach Quartalsende sortiert."""
    query = {"ticker": ticker, "statement_type": statement_type, "fiscal_year": year}
    return list(db[STATEMENTS].find(query, {"_id": 0}).sort("period_end", ASCENDING))


def get_last_quarters(db: Database, ticker: str, statement_type: str, until: datetime, count: int = 4) -> list[dict]:
    """Die letzten `count` Quartale mit Quartalsende am oder vor `until` (für TTM zum Stichtag)."""
    query = {"ticker": ticker, "statement_type": statement_type, "period_end": {"$lte": until}}
    docs = db[STATEMENTS].find(query, {"_id": 0}).sort("period_end", DESCENDING).limit(count)
    return list(reversed(list(docs)))     # wieder chronologisch: ältestes zuerst



def get_company(db: Database, ticker: str) -> dict | None:
    return db[COMPANIES].find_one({"ticker": ticker}, {"_id": 0})


def get_price_on_or_before(db: Database, ticker: str, day: datetime) -> dict | None:
    """Letzter Handelstag am oder vor `day` (Wochenende/Feiertag -> Vortag)."""
    return db[PRICES].find_one({"ticker": ticker, "date": {"$lte": day}}, {"_id": 0},
                               sort=[("date", DESCENDING)])


def get_daily_value(db: Database, series: str, day: datetime) -> dict | None:
    """Tägliche Reihe (risikofreier Zins): Wert am Stichtag oder letzter davor."""
    return db[MARKET_DATA].find_one({"series": series, "date": {"$lte": day}}, {"_id": 0},
                                    sort=[("date", DESCENDING)])


def get_yearly_value(db: Database, series: str, year: int) -> dict | None:
    """Jährliche Reihe (ERP, ICR-Tabelle): Wert des Jahres oder letztes Jahr davor."""
    return db[MARKET_DATA].find_one({"series": series, "year": {"$lte": year}}, {"_id": 0},
                                    sort=[("year", DESCENDING)])


def get_index_changes(db: Database) -> list[dict]:
    """Alle Änderungen der Indexzusammensetzung (nur ca. 1.500 Dokumente)."""
    return list(db[INDEX_CHANGES].find({}, {"_id": 0, "date": 1, "added": 1, "removed": 1}))


def get_tickers_in_sector(db: Database, sector: str) -> list[str]:
    return db[COMPANIES].distinct("ticker", {"sector": sector})


def get_all_quarters(db: Database, ticker: str, statement_type: str) -> list[dict]:
    """Alle Quartale einer Berichtsart, chronologisch."""
    query = {"ticker": ticker, "statement_type": statement_type}
    return list(db[STATEMENTS].find(query, {"_id": 0}).sort("period_end", ASCENDING))


def get_prices(db: Database, ticker: str, start: datetime, end: datetime) -> list[dict]:
    """Alle Schlusskurse zwischen start und end, chronologisch (für Kurslinien im Verlauf)."""
    query = {"ticker": ticker, "date": {"$gte": start, "$lte": end}}
    return list(db[PRICES].find(query, {"_id": 0, "date": 1, "close": 1}).sort("date", ASCENDING))