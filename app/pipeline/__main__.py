"""Bewertung aus der Datenbank: python -m app.pipeline TICKER DATUM [--beta 1.092] [--debt-ratio 0.0756]"""

import argparse
from dataclasses import asdict
from datetime import datetime, timezone

from app.config import load_settings
from app.db.connection import get_database
from app.domain.valuation import ValuationError
from app.pipeline.run import latest_results, run_valuation

PERCENT_FIELDS = {"risk_free_rate", "equity_risk_premium", "debt_ratio_stable"}


def main() -> int:
    parser = argparse.ArgumentParser(description="DCF-Bewertung zu einem Stichtag")
    parser.add_argument("ticker", help="z. B. AAPL")
    parser.add_argument("date", help="Stichtag im Format JJJJ-MM-TT, z. B. 2024-10-16")
    parser.add_argument("--beta", type=float, help="Beta vorgeben statt aus dem Profil")
    parser.add_argument("--debt-ratio", type=float, help="FK-Quote der stabilen Phase vorgeben, z. B. 0.0756")
    parser.add_argument("--nicht-speichern", action="store_true", help="nur rechnen, nichts in die Datenbank schreiben")
    args = parser.parse_args()

    day = datetime.strptime(args.date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    db = get_database(load_settings())
    try:
        collected, v, run_id = run_valuation(db, args.ticker.upper(), day, args.beta, args.debt_ratio,
                                             save=not args.nicht_speichern)
    except ValuationError as exc:
        print(f"Bewertung nicht möglich: {exc}")
        return 1

    print(f"\n{v.ticker} zum {day:%d.%m.%Y} – {v.path}, Typ {v.company_type}\n")
    print("Rohdaten (Beträge in Mio. USD)")
    for name, number in asdict(collected.inputs).items():
        if name in ("ticker", "sector") or number is None:
            continue
        if name in PERCENT_FIELDS:
            text = f"{number:.2%}"
        elif abs(number) >= 100_000:          # Geldbeträge in Mio. anzeigen
            text = f"{number / 1e6:,.2f}"
        else:
            text = f"{number:,.3f}"
        print(f"  {name:<28} {text:>16}")
    print("\nQuellen")
    for key, text in collected.sources.items():
        print(f"  {key:<28} {text}")
    discount = v.computed.get("wacc", v.computed["cost_of_equity"])
    print(f"\nDiskontierungssatz {discount:.2%}, Wachstum Start {v.computed['g_start']:.2%} "
          f"({v.computed['g_source']}), stabil {v.computed['g_stable']:.2%}")
    print(f"Fairer Wert {v.intrinsic_value:.2f} $  |  Kurs {v.market_price:.2f} $  |  "
          f"Abweichung {v.difference_percent:+.1%}  ->  {v.investment_signal}")
    for note in v.notes:
        print("Hinweis:", note)

    if run_id:
        print(f"\nGespeichert (run_id {run_id}). Letzte Bewertungen von {v.ticker}:")
        for r in latest_results(db, v.ticker, limit=5):
            print(f"  {r['created_at']:%d.%m.%Y %H:%M}  Stichtag {r['valuation_date']:%d.%m.%Y}  "
                  f"{r['intrinsic_value']:>9.2f} $  {r['investment_signal']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())