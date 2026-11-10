"""Quartalsberichte (GuV, Bilanz, Cashflow, KeyMetrics, Ratios) aus FMP-Dateien nach MongoDB."""

import json
from datetime import datetime, timezone
from pathlib import Path

from pymongo import ReplaceOne
from pymongo.database import Database

from app.db.schema import STATEMENT_KEY, STATEMENTS
from app.importer.files import STATEMENT_FILES

# Felder, die wir nach oben ziehen bzw. nicht unter "data" brauchen.
# Neuere FMP-Dateien schreiben "fiscalYear"/"filingDate", ältere "calendarYear"/"fillingDate".
META_FIELDS = {
    "date", "symbol", "reportedCurrency", "cik", "fillingDate", "filingDate", "acceptedDate",
    "calendarYear", "fiscalYear", "period", "link", "finalLink",
}
VALID_PERIODS = {"Q1", "Q2", "Q3", "Q4"}


def parse_date(text) -> datetime | None:
    """'2026-03-28' oder '2026-05-01 10:01:00' -> Datum in UTC; ungültig -> None."""
    try:
        return datetime.strptime(str(text)[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def to_document(record: dict, ticker: str, statement_type: str, source_file: str, now: datetime) -> dict | None:
    """Ein FMP-Quartal -> ein MongoDB-Dokument. Unbrauchbare Datensätze -> None."""
    try:
        fiscal_year = int(record.get("fiscalYear") or record.get("calendarYear"))
    except (TypeError, ValueError):
        return None
    period = record.get("period")
    period_end = parse_date(record.get("date"))
    if period not in VALID_PERIODS or period_end is None:
        return None
    return {
        "ticker": ticker,
        "statement_type": statement_type,
        "fiscal_year": fiscal_year,
        "period": period,
        "period_end": period_end,
        "filing_date": parse_date(record.get("filingDate") or record.get("fillingDate")),
        "currency": record.get("reportedCurrency"),
        "source": {"provider": "Financial Modeling Prep", "file": source_file},
        "imported_at": now,
        "data": {key: value for key, value in record.items() if key not in META_FIELDS},
    }


def import_statement_file(db: Database, path: Path, ticker: str, kind: str,
                          now: datetime | None = None) -> tuple[int, int]:
    """Liest eine Datei und speichert alle Quartale. Rückgabe: (gespeichert, übersprungen)."""
    now = now or datetime.now(timezone.utc)
    statement_type = STATEMENT_FILES[kind]
    records = json.loads(path.read_text(encoding="utf-8"))
    if not records:
        return 0, 0
    if not isinstance(records, list):
        raise ValueError(f"{path.name}: Liste erwartet, {type(records).__name__} gefunden")

    operations, skipped = [], 0
    for record in records:
        doc = to_document(record, ticker, statement_type, path.name, now)
        if doc is None:
            skipped += 1
            continue
        key = {field: doc[field] for field in STATEMENT_KEY}
        operations.append(ReplaceOne(key, doc, upsert=True))

    if operations:
        db[STATEMENTS].bulk_write(operations, ordered=False)
    return len(operations), skipped


if __name__ == "__main__":
    from app.config import load_settings
    from app.db.connection import get_database
    from app.db.schema import ensure_indexes

    db = get_database(load_settings())
    ensure_indexes(db)
    path = next(Path("data").rglob("AAPL_IncomeStatement.json"))
    saved, skipped = import_statement_file(db, path, "AAPL", "IncomeStatement")
    print(f"{path}: {saved} Quartale gespeichert, {skipped} übersprungen")
    print("Dokumente in statements:", db[STATEMENTS].count_documents({}))