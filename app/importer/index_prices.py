"""S&P-500-Kursindex (Datei ^GSPC.json) -> Collection prices mit Ticker "^GSPC" – für die Beta-Regression.

Aufruf: python -m app.importer.index_prices            (sucht ^GSPC.json im Ordner data und darunter)
        python -m app.importer.index_prices PFAD/ZUM/ORDNER
Format der Datei: {"2024-10-16": {"Open": ..., "High": ..., "Low": ..., "Close": ..., ...}, ...}
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from pymongo import ReplaceOne
from pymongo.database import Database

from app.config import load_settings
from app.db.connection import get_database
from app.db.schema import PRICES

INDEX_TICKER = "^GSPC"


def parse_index_file(path: Path) -> list[dict]:
    """Ein Dokument je Handelstag mit Schlusskurs. Akzeptiert auch eine Liste von Zeilen mit Feld "date"."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    rows = raw.items() if isinstance(raw, dict) else ((row.get("date"), row) for row in raw)
    docs = []
    for day, values in rows:
        close = values.get("Close", values.get("close")) if isinstance(values, dict) else None
        if not day or close is None:
            continue
        date = datetime.strptime(str(day)[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        docs.append({"ticker": INDEX_TICKER, "date": date, "close": float(close)})
    return docs


def import_index(db: Database, path: Path, now: datetime) -> int:
    operations = [ReplaceOne({"ticker": INDEX_TICKER, "date": doc["date"]},
                             {**doc, "source": {"file": path.name}, "imported_at": now}, upsert=True)
                  for doc in parse_index_file(path)]
    if operations:
        db[PRICES].bulk_write(operations, ordered=False)
    return len(operations)


def main() -> int:
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data")
    files = sorted(folder.rglob(f"{INDEX_TICKER}.json"))
    if not files:
        print(f"Keine Datei {INDEX_TICKER}.json unter {folder.resolve()} gefunden.")
        return 1
    db = get_database(load_settings())
    count = import_index(db, files[-1], datetime.now(timezone.utc))
    print(f"{count} Tageskurse aus {files[-1]} gespeichert (Ticker {INDEX_TICKER}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())