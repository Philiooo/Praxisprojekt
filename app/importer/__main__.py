"""Import aller FMP-Dateien: python -m app.importer [Ordner]"""

import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from pymongo.database import Database

from app.config import load_settings
from app.db.connection import get_database, ping
from app.db.schema import COMPANIES, STATEMENTS, ensure_indexes
from app.importer.files import STATEMENT_FILES, find_files
from app.importer.profiles import import_profile_file
from app.importer.statements import import_statement_file
from app.db.schema import COMPANIES, PRICES, STATEMENTS, ensure_indexes
from app.importer.prices import import_prices_file


def import_statements(db: Database, found: list, now: datetime, errors: list) -> None:
    files = [(path, ticker, kind) for path, ticker, kind in found if kind in STATEMENT_FILES]
    print(f"Berichte: {len(files)} Dateien ...", flush=True)
    saved = skipped = empty = 0
    for number, (path, ticker, kind) in enumerate(files, start=1):
        try:
            n_saved, n_skipped = import_statement_file(db, path, ticker, kind, now)
        except Exception as exc:          # eine kaputte Datei soll den Rest nicht stoppen
            errors.append(f"{path.name}: {type(exc).__name__}: {exc}")
            continue
        saved += n_saved
        skipped += n_skipped
        if n_saved == 0 and n_skipped == 0:
            empty += 1
        if number % 500 == 0:
            print(f"  {number} von {len(files)} ...", flush=True)
    print(f"  gespeichert {saved}, übersprungen {skipped}, leere Dateien {empty}")


def import_profiles(db: Database, found: list, now: datetime, errors: list) -> None:
    files = [(path, ticker) for path, ticker, kind in found if kind == "Profile"]
    print(f"Profile: {len(files)} Dateien ...", flush=True)
    saved = empty = 0
    for path, ticker in files:
        try:
            if import_profile_file(db, path, ticker, now):
                saved += 1
            else:
                empty += 1
        except Exception as exc:
            errors.append(f"{path.name}: {type(exc).__name__}: {exc}")
    print(f"  gespeichert {saved}, leere Dateien {empty}")

def import_prices(db: Database, found: list, now: datetime, errors: list) -> None:
    files = [(path, ticker) for path, ticker, kind in found if kind == "eod_prices"]
    print(f"Kurse: {len(files)} Dateien ...", flush=True)
    saved = skipped = empty = 0
    for number, (path, ticker) in enumerate(files, start=1):
        try:
            n_saved, n_skipped = import_prices_file(db, path, ticker, now)
        except Exception as exc:
            errors.append(f"{path.name}: {type(exc).__name__}: {exc}")
            continue
        saved += n_saved
        skipped += n_skipped
        if n_saved == 0 and n_skipped == 0:
            empty += 1
        if number % 200 == 0:
            print(f"  {number} von {len(files)} ...", flush=True)
    print(f"  gespeichert {saved}, übersprungen {skipped}, leere Dateien {empty}")


def main(folder: Path) -> int:
    db = get_database(load_settings())
    ok, message = ping(db)
    if not ok:
        print(message)
        return 1
    ensure_indexes(db)

    found, _ = find_files(folder)
    now = datetime.now(timezone.utc)
    errors: list[str] = []
    start = time.perf_counter()

    import_profiles(db, found, now, errors)
    import_statements(db, found, now, errors)
    import_prices(db, found, now, errors)

    print(f"\nFertig in {time.perf_counter() - start:.0f} s, Dateien mit Fehler: {len(errors)}")
    for line in errors[:20]:
        print("    " + line)
    for name in (COMPANIES, STATEMENTS, PRICES):
        print(f"  {name}: {db[name].count_documents({})} Dokumente")
    return 1 if errors else 0


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data")
    sys.exit(main(folder))