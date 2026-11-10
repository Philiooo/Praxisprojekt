"""Dateien im Datenordner finden und am Namen erkennen: <TICKER>_<Art>.json"""

import re
from pathlib import Path

# Dateiart im Dateinamen -> Bezeichnung in der Datenbank
STATEMENT_FILES = {
    "IncomeStatement": "income_statement",
    "BalanceSheet": "balance_sheet",
    "CashflowStatement": "cash_flow_statement",
    "KeyMetrics": "key_metrics",
    "Ratios": "ratios",
}
OTHER_FILES = ("Profile", "eod_prices")

# Regulärer Ausdruck: Ticker (Großbuchstaben, Ziffern, Punkt, Bindestrich), Unterstrich, Art, .json
FILE_PATTERN = re.compile(
    r"^(?P<ticker>[A-Z0-9.\-]+)_(?P<kind>" + "|".join([*STATEMENT_FILES, *OTHER_FILES]) + r")\.json$"
)


def classify_file(path: Path) -> tuple[str, str] | None:
    """'AAPL_IncomeStatement.json' -> ('AAPL', 'IncomeStatement'); passt der Name nicht -> None."""
    match = FILE_PATTERN.match(path.name)
    if match is None:
        return None
    return match["ticker"], match["kind"]


def find_files(folder: Path) -> tuple[list[tuple[Path, str, str]], list[Path]]:
    """Alle JSON-Dateien im Ordner und allen Unterordnern: (erkannte Dateien, ignorierte Dateien)."""
    found, ignored = [], []
    for path in sorted(folder.rglob("*.json")):
        if "__MACOSX" in path.parts:      # Mac-Hilfsdateien aus der ZIP überspringen
            continue
        result = classify_file(path)
        if result is None:
            ignored.append(path)
        else:
            ticker, kind = result
            found.append((path, ticker, kind))
    return found, ignored


if __name__ == "__main__":
    from collections import Counter

    found, ignored = find_files(Path("data"))
    print(f"{len(found)} Dateien erkannt, {len({t for _, t, _ in found})} Unternehmen")
    for kind, count in Counter(k for _, _, k in found).most_common():
        print(f"  {kind:<20} {count}")
    print("Ignoriert:", [p.name for p in ignored])