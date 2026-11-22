"""Systematischer Rückblick über alle Unternehmen des S&P 500 (Auswertung, keine Änderung am Modell).

Aufruf (einmalig, dauert je nach Rechner ein bis zwei Stunden; abbrechen und neu starten ist jederzeit möglich,
fertige Bewertungen werden nicht noch einmal gerechnet):
    python -m app.pipeline.backtest                 # bewerten und auswerten
    python -m app.pipeline.backtest --nur-auswertung   # nur auswerten, was schon gespeichert ist
    python -m app.pipeline.backtest --limit 20      # Probelauf mit 20 Unternehmen je Jahr (Zeit abschätzen)

Vorgehen:
- Ein Stichtag je Jahr (Standard 15.11.2015 bis 15.11.2024). Mitte November sind die Berichte zum dritten
  Quartal eingereicht (SEC-Frist 40 Tage). Die Jahre überlappen sich nicht.
- Bewertet werden alle Mitglieder des S&P 500 am jeweiligen Stichtag mit dem unveränderten Modell (kein
  Survivorship-Bias bei der Auswahl). Gespeichert wie jede Bewertung, gekennzeichnet mit series = "rueckblick".
- Danach je Unternehmen die Kursrendite der 365 Tage nach dem Stichtag minus die des S&P 500 (Mehrrendite).
  Unternehmen ohne Kurs ein Jahr später (Übernahme, Insolvenz) fallen heraus und werden gezählt.
- Auswertung in app/domain/evaluation.py: Quintile, Indikation, Rangkorrelation je Jahr.
"""

import argparse
import time
from datetime import datetime, timedelta, timezone

from pymongo.database import Database

from app.config import load_settings
from app.db.connection import get_database
from app.db.repository import get_index_changes, get_price_on_or_before
from app.db.schema import DCF_RESULTS
from app.domain.evaluation import QUINTILES, SIGNALS, summarize
from app.domain.index_membership import members_at
from app.domain.valuation import MODEL_VERSION, ValuationError
from app.pipeline.inputs import MARKET_INDEX, MAX_PRICE_AGE_DAYS
from app.pipeline.run import run_valuation

SERIES = "rueckblick"
HOLDING_DAYS = 365


def valuation_days(first: int, last: int, month: int = 11, day: int = 15) -> list[datetime]:
    return [datetime(year, month, day, tzinfo=timezone.utc) for year in range(first, last + 1)]


def done_tickers(db: Database, day: datetime) -> set[str]:
    """Unternehmen, die zu diesem Stichtag mit der aktuellen Modellversion schon bewertet sind."""
    return set(db[DCF_RESULTS].distinct("ticker", {"series": SERIES, "valuation_date": day,
                                                   "model_version": MODEL_VERSION}))


def run_year(db: Database, day: datetime, limit: int | None = None) -> tuple[int, int, dict[str, str]]:
    """Bewertet alle Mitglieder am Stichtag, die noch fehlen. Rückgabe: (neu bewertet, Mitglieder, Fehler)."""
    members = sorted(members_at(get_index_changes(db), day))[:limit]
    missing = [t for t in members if t not in done_tickers(db, day)]
    errors, started = {}, time.time()
    for number, ticker in enumerate(missing, 1):
        try:
            run_valuation(db, ticker, day, series=SERIES)
        except (ValuationError, ZeroDivisionError) as exc:
            errors[ticker] = str(exc)
        if number % 25 == 0 or number == len(missing):
            print(f"  {day:%Y}: {number}/{len(missing)} ({time.time() - started:.0f} s)", flush=True)
    return len(missing) - len(errors), len(members), errors


def price_return(db: Database, ticker: str, start: datetime, end: datetime) -> float | None:
    """Kursrendite zwischen zwei Tagen (letzter Kurs am oder vor dem Tag, höchstens 10 Tage alt)."""
    a, b = get_price_on_or_before(db, ticker, start), get_price_on_or_before(db, ticker, end)
    if not a or not b or (start - a["date"]).days > MAX_PRICE_AGE_DAYS or (end - b["date"]).days > MAX_PRICE_AGE_DAYS:
        return None
    return b["close"] / a["close"] - 1 if a["close"] else None


def collect_points(db: Database, days: list[datetime]) -> tuple[list[dict], dict[int, int]]:
    """Je gespeicherter Bewertung: Abweichung am Stichtag und Mehrrendite im Jahr danach.
    Rückgabe: (Punkte, je Jahr die Zahl der Bewertungen ohne Kurs ein Jahr später)."""
    points, dropped = [], {}
    for day in days:
        end = day + timedelta(days=HOLDING_DAYS)
        market = price_return(db, MARKET_INDEX, day, end)
        if market is None:
            continue                                   # Jahr noch nicht abgeschlossen
        latest = {}
        for r in db[DCF_RESULTS].find({"series": SERIES, "valuation_date": day, "model_version": MODEL_VERSION},
                                      {"_id": 0, "ticker": 1, "path": 1, "difference_percent": 1}
                                      ).sort("created_at", 1):
            latest[r["ticker"]] = r                     # spätere Läufe ersetzen frühere
        for ticker, r in latest.items():
            stock = price_return(db, ticker, day, end)
            if stock is None:
                dropped[day.year] = dropped.get(day.year, 0) + 1
                continue
            points.append({"year": day.year, "ticker": ticker, "path": r["path"],
                           "difference": r["difference_percent"], "excess": stock - market})
    return points, dropped


def pct(x: float | None) -> str:
    return "–" if x is None else f"{x * 100:+.1f} %".replace(".", ",")


def share(x: float | None) -> str:
    return "–" if x is None else f"{x * 100:.0f} %"


def report(title: str, points: list[dict]) -> None:
    """Ergebnis als Markdown-Tabellen (zum Übernehmen in die README)."""
    s = summarize(points)
    print(f"\n### {title} (n = {s['n']})\n")
    print("| Quintil | n | Mehrrendite Mittel | Median | Anteil besser als Markt |\n|---|---:|---:|---:|---:|")
    for q, g in s["quintiles"].items():
        name = f"Q{q}" + (" (am günstigsten)" if q == 1 else " (am teuersten)" if q == QUINTILES else "")
        print(f"| {name} | {g['n']} | {pct(g['mean'])} | {pct(g['median'])} | {share(g['hit_rate'])} |")
    print("\n| Indikation | n | Mehrrendite Mittel | Median | Anteil besser als Markt |\n|---|---:|---:|---:|---:|")
    for name in SIGNALS:
        g = s["signals"][name]
        print(f"| {name} | {g['n']} | {pct(g['mean'])} | {pct(g['median'])} | {share(g['hit_rate'])} |")
    years = " · ".join(f"{y}: {'–' if c is None else f'{c:+.2f}'}" for y, c in s["correlation_by_year"].items())
    mean = "–" if s["correlation_mean"] is None else f"{s['correlation_mean']:+.2f}"
    print(f"\nRangkorrelation je Jahr: {years}".replace(".", ","))
    print(f"Mittelwert {mean} · positiv in {s['years_positive']} von {s['years']} Jahren".replace(".", ","))


def main() -> int:
    parser = argparse.ArgumentParser(description="Systematischer Rückblick über alle S&P-500-Unternehmen")
    parser.add_argument("--von", type=int, default=2015, help="erstes Jahr (Stichtag 15.11.)")
    parser.add_argument("--bis", type=int, default=2024, help="letztes Jahr (Stichtag 15.11.)")
    parser.add_argument("--limit", type=int, help="nur die ersten N Unternehmen je Jahr (Probelauf)")
    parser.add_argument("--nur-auswertung", action="store_true", help="nichts bewerten, nur auswerten")
    args = parser.parse_args()

    db = get_database(load_settings())
    days = valuation_days(args.von, args.bis)
    if not args.nur_auswertung:
        for day in days:
            started = time.time()
            valued, members, errors = run_year(db, day, args.limit)
            print(f"{day:%d.%m.%Y}: {members} Mitglieder, {valued} neu bewertet, {len(errors)} nicht bewertbar "
                  f"({time.time() - started:.0f} s)", flush=True)

    points, dropped = collect_points(db, days)
    print(f"\nModell {MODEL_VERSION} · Stichtage {days[0]:%d.%m.%Y} bis {days[-1]:%d.%m.%Y} · Haltedauer "
          f"{HOLDING_DAYS} Tage · Mehrrendite = Kursrendite − S&P 500 (ohne Dividenden)")
    print("Ohne Kurs ein Jahr später (herausgefallen): "
          + (", ".join(f"{y}: {n}" for y, n in sorted(dropped.items())) or "keine"))
    report("Alle Unternehmen", points)
    report("FCFF-Pfad (ohne Finanzwerte)", [p for p in points if p["path"] == "FCFF"])
    report("FCFE-Pfad (Finanzwerte)", [p for p in points if p["path"] == "FCFE"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())