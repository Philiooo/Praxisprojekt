"""Tageskurse aus <TICKER>_eod_prices.json -> Collection prices (ein Dokument je Ticker und Tag)."""

import json
from datetime import datetime, timezone
from pathlib import Path

from pymongo import ReplaceOne
from pymongo.database import Database

from app.db.schema import PRICES
from app.importer.statements import parse_date

# FMP-Feldname -> Feldname in der Datenbank
PRICE_FIELDS = {"open": "open", "high": "high", "low": "low", "close": "close",
                "adjClose": "adj_close", "volume": "volume"}


def import_prices_file(db: Database, path: Path, ticker: str,
                       now: datetime | None = None) -> tuple[int, int]:
    """Speichert alle Handelstage. Rückgabe: (gespeichert, übersprungen)."""
    now = now or datetime.now(timezone.utc)
    content = json.loads(path.read_text(encoding="utf-8"))
    # Ältere FMP-Dateien: {"symbol": ..., "historical": [...]}; neuere: direkt eine Liste
    rows = content.get("historical", []) if isinstance(content, dict) else content
    if not rows:
        return 0, 0

    operations, skipped, seen = [], 0, set()
    for row in rows:
        day = parse_date(row.get("date"))
        if day is None or row.get("close") is None or day in seen:   # kaputt oder doppelt
            skipped += 1
            continue
        seen.add(day)
        doc = {"ticker": ticker, "date": day, "imported_at": now}
        for fmp_name, db_name in PRICE_FIELDS.items():
            doc[db_name] = row.get(fmp_name)
        operations.append(ReplaceOne({"ticker": ticker, "date": day}, doc, upsert=True))

    if operations:
        db[PRICES].bulk_write(operations, ordered=False)
    return len(operations), skipped