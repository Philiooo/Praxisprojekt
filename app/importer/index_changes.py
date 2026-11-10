"""Änderungen der S&P-500-Zusammensetzung -> Collection index_changes (ein Dokument je Ereignis).

Die Datei enthält immer die vollständige Historie. Deshalb wird der Bestand bei jedem
Import komplett ersetzt statt einzeln abgeglichen.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

from pymongo.database import Database

from app.db.schema import INDEX_CHANGES
from app.importer.statements import parse_date

FILE_PREFIX = "sp_500_constituents_historical"
INDEX_NAME = "S&P 500"


def import_index_changes(db: Database, path: Path, now: datetime | None = None) -> tuple[int, int]:
    """Rückgabe: (gespeichert, übersprungen)."""
    now = now or datetime.now(timezone.utc)
    records = json.loads(path.read_text(encoding="utf-8"))

    docs, skipped = [], 0
    for record in records:
        date = parse_date(record.get("date"))
        if date is None:
            skipped += 1
            continue
        docs.append({
            "index": INDEX_NAME,
            "date": date,
            "added": record.get("symbol") or None,                  # "" -> None
            "added_name": (record.get("addedSecurity") or "").strip() or None,
            "removed": record.get("removedTicker") or None,
            "removed_name": (record.get("removedSecurity") or "").strip() or None,
            "reason": (record.get("reason") or "").strip() or None,
            "source": {"provider": "Financial Modeling Prep", "file": path.name},
            "imported_at": now,
        })

    db[INDEX_CHANGES].delete_many({"index": INDEX_NAME})       # alten Stand entfernen
    if docs:
        db[INDEX_CHANGES].insert_many(docs)                     # neuen Stand komplett einfügen
    return len(docs), skipped


def find_latest_file(folder: Path) -> Path | None:
    """Neueste Datei sp_500_constituents_historical_*.json (Datum steht im Namen)."""
    files = sorted(folder.rglob(f"{FILE_PREFIX}*.json"))
    return files[-1] if files else None


if __name__ == "__main__":
    from app.config import load_settings
    from app.db.connection import get_database
    from app.db.schema import ensure_indexes

    db = get_database(load_settings())
    ensure_indexes(db)
    path = find_latest_file(Path("data"))
    if path is None:
        print(f"Keine Datei {FILE_PREFIX}*.json in data gefunden")
    else:
        saved, skipped = import_index_changes(db, path)
        print(f"{path.name}: {saved} Ereignisse gespeichert, {skipped} übersprungen")