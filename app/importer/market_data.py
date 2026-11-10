"""Kapitalmarktdaten aus Excel -> Collection market_data.

Alle Zinssätze werden als Dezimalzahl gespeichert: 4,02 % -> 0.0402
"""

import math
import re
import warnings
from datetime import datetime, timezone
from pathlib import Path

import openpyxl
from openpyxl.workbook import Workbook
from pymongo import ReplaceOne
from pymongo.database import Database

from app.db.schema import MARKET_DATA

RISK_FREE = "risk_free_rate"
ERP = "equity_risk_premium"
ICR = "icr_table"


# --------------------------------------------------------------------------- Risikofreier Zins (FRED DGS10)


def is_risk_free_file(wb: Workbook) -> bool:
    """Erkennt die FRED-Datei am Inhalt: Blatt 'Daily', zweite Spalte heißt 'DGS10'."""
    if "Daily" not in wb.sheetnames:
        return False
    header = next(wb["Daily"].iter_rows(max_row=1, values_only=True), ())
    return len(header) > 1 and str(header[1]).strip().upper() == "DGS10"


def import_risk_free(db: Database, wb: Workbook, source_file: str, now: datetime) -> tuple[int, int]:
    """Ein Dokument je Tag. Rückgabe: (gespeichert, übersprungen)."""
    operations, skipped = [], 0
    for row in wb["Daily"].iter_rows(min_row=2, values_only=True):   # ab Zeile 2: Kopfzeile auslassen
        day, value = row[0], row[1]
        if not isinstance(day, datetime) or not isinstance(value, (int, float)) or math.isnan(value):
            skipped += 1                  # Feiertage: kein Handel, Zelle leer
            continue
        date = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
        doc = {
            "series": RISK_FREE,
            "date": date,
            "value": round(value / 100, 4),   # Prozent -> Dezimalzahl (gerundet auf 4 Nachkommastellen)
            "source": {"provider": "FRED", "series_id": "DGS10", "file": source_file},
            "imported_at": now,
        }
        operations.append(ReplaceOne({"series": RISK_FREE, "date": date}, doc, upsert=True))
    if operations:
        db[MARKET_DATA].bulk_write(operations, ordered=False)
    return len(operations), skipped


# --------------------------------------------------------------------------- Marktrisikoprämie (Damodaran)

ERP_SHEET = "Historical Impl Premiums"
ERP_COLUMN = "Implied ERP (FCFE)"


def is_erp_file(wb: Workbook) -> bool:
    return ERP_SHEET in wb.sheetnames


def import_erp(db: Database, wb: Workbook, source_file: str, now: datetime) -> tuple[int, int]:
    """Ein Dokument je Jahr (Stand Jahresende). Rückgabe: (gespeichert, übersprungen)."""
    rows = list(wb[ERP_SHEET].iter_rows(values_only=True))
    # Kopfzeile suchen: die Zeile, in der in Spalte A "Year" steht
    header_index = next(i for i, row in enumerate(rows) if row and row[0] == "Year")
    header = [str(cell).strip() if cell else "" for cell in rows[header_index]]
    column = header.index(ERP_COLUMN)

    operations, skipped = [], 0
    for row in rows[header_index + 1:]:
        year, value = row[0], row[column]
        if not isinstance(year, int):
            break                         # Ende der Jahrestabelle, danach folgen andere Tabellen
        if not isinstance(value, (int, float)):
            skipped += 1
            continue
        doc = {
            "series": ERP,
            "year": year,
            "value": float(value),        # steht schon als Dezimalzahl in der Datei
            "source": {"provider": "Damodaran", "column": ERP_COLUMN, "file": source_file},
            "imported_at": now,
        }
        operations.append(ReplaceOne({"series": ERP, "year": year}, doc, upsert=True))
    if operations:
        db[MARKET_DATA].bulk_write(operations, ordered=False)
    return len(operations), skipped


# --------------------------------------------------------------------------- ICR-Tabellen (Damodaran)


def parse_icr_class(label) -> float:
    """Untergrenze der ICR-Klasse: '≥ 8,50' -> 8.5; '6,50 – 8,49' -> 6.5; '< 0,20' -> -inf."""
    text = str(label).strip()
    if text.startswith("<"):
        return float("-inf")              # unterste Klasse: alles darunter, auch negative ICR
    number = re.search(r"\d+(,\d+)?", text).group()
    return float(number.replace(",", "."))


def is_icr_file(wb: Workbook) -> bool:
    year_sheets = [name for name in wb.sheetnames if name.isdigit()]
    if not year_sheets:
        return False
    first_rows = wb[year_sheets[0]].iter_rows(max_row=10, values_only=True)
    return any(row and row[0] == "ICR-Klasse" for row in first_rows)


def import_icr(db: Database, wb: Workbook, source_file: str, now: datetime) -> tuple[int, int]:
    """Ein Dokument je Jahr mit allen Klassen. Rückgabe: (gespeichert, übersprungen)."""
    operations, skipped = [], 0
    for name in wb.sheetnames:
        if not name.isdigit():
            continue                      # z. B. Blatt "Uebersicht"
        year = int(name)
        rows = list(wb[name].iter_rows(values_only=True))
        source = str(rows[1][0] or "").removeprefix("Quelle: ")
        start = next(i for i, row in enumerate(rows) if row and row[0] == "ICR-Klasse")

        classes = []
        for row in rows[start + 1:]:
            if not row or row[0] is None:
                continue
            classes.append({
                "min_icr": parse_icr_class(row[0]),
                "rating": str(row[1]).replace("–", "-"),   # Gedankenstrich -> Bindestrich
                "spread": row[3],
            })
        if not classes or any(not isinstance(c["spread"], (int, float)) for c in classes):
            skipped += 1                  # Jahr noch nicht befüllt
            continue

        classes.sort(key=lambda c: c["min_icr"], reverse=True)   # von AAA abwärts
        doc = {
            "series": ICR,
            "year": year,
            "classes": classes,
            "source": {"provider": "Damodaran", "note": source, "file": source_file},
            "imported_at": now,
        }
        operations.append(ReplaceOne({"series": ICR, "year": year}, doc, upsert=True))
    if operations:
        db[MARKET_DATA].bulk_write(operations, ordered=False)
    return len(operations), skipped


# --------------------------------------------------------------------------- Aufruf

# Welche Datei ist was: (Bezeichnung, Erkennungsfunktion, Importfunktion)
IMPORTERS = [
    ("Zins", is_risk_free_file, import_risk_free),
    ("ERP", is_erp_file, import_erp),
    ("ICR", is_icr_file, import_icr),
]

if __name__ == "__main__":
    from app.config import load_settings
    from app.db.connection import get_database
    from app.db.schema import ensure_indexes

    db = get_database(load_settings())
    ensure_indexes(db)
    now = datetime.now(timezone.utc)
    for path in sorted(Path("data").rglob("*.xlsx")):
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        for label, detect, run_import in IMPORTERS:
            if detect(wb):
                saved, skipped = run_import(db, wb, path.name, now)
                print(f"{path.name}: {label} – {saved} gespeichert, {skipped} übersprungen")
                break
        else:
            print(f"{path.name}: nicht erkannt")

# ---------------------------------------------------------------------------- Warnings

# Damodarans Excel-Datei enthält eine Druck-Kopfzeile, die openpyxl nicht lesen kann (harmlos)
warnings.filterwarnings("ignore", message="Cannot parse header or footer")