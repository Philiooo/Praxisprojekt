"""Geschäftsjahreswerte aus Quartalsberichten bilden.

FMP liefert die Abschlüsse quartalsweise, die Bewertung (WI-Projekt Kap. 5) arbeitet mit Jahreswerten.
Regeln:
- Stromgrößen (GuV, Cashflow): Summe der vier Quartale.
- Bestandsgrößen (Bilanz): Stand am Ende des letzten Quartals.
- Ausnahmen wie Aktienanzahl oder Kassenbestand: siehe Mengen unten.

Dieses Modul greift nicht auf die Datenbank zu. Es bekommt fertige Quartalsdokumente
und rechnet nur. Dadurch lässt es sich einfach testen.
"""

from dataclasses import dataclass
from datetime import datetime

QUARTERS = ("Q1", "Q2", "Q3", "Q4")
FLOW_TYPES = {"income_statement", "cash_flow_statement"}
STOCK_TYPES = {"balance_sheet"}

# Stromgrößen-Berichte enthalten einige Felder, die man nicht addieren darf:
LAST_QUARTER_FIELDS = {"weightedAverageShsOut", "weightedAverageShsOutDil", "cashAtEndOfPeriod"}
FIRST_QUARTER_FIELDS = {"cashAtBeginningOfPeriod"}
NOT_SUMMABLE = {  # Quoten und Ergebnis je Aktie: Summe wäre falsch, bei Bedarf aus den Summen neu berechnen
    "grossProfitRatio", "ebitdaratio", "operatingIncomeRatio", "incomeBeforeTaxRatio",
    "netIncomeRatio", "eps", "epsdiluted",
}


class IncompleteYear(ValueError):
    """Die Quartale reichen nicht für einen Jahreswert."""


@dataclass
class FiscalYear:
    ticker: str
    statement_type: str
    label: str              # z. B. "GJ 2024" oder "TTM bis 28.09.2024"
    period_start: datetime  # Ende des ersten Quartals
    period_end: datetime    # Ende des letzten Quartals
    values: dict
    currency: str | None


def sum_or_none(values: list) -> float | None:
    """Summe der vier Werte; fehlt einer oder ist keine Zahl -> None (unbekannt, nicht 0!)."""
    if any(not isinstance(v, (int, float)) or isinstance(v, bool) for v in values):
        return None
    return sum(values)


def combine_quarters(quarters: list[dict], label: str) -> FiscalYear:
    """Fasst genau vier aufeinanderfolgende Quartale zusammen (für Geschäftsjahr und TTM)."""
    if len(quarters) != 4:
        raise IncompleteYear(f"{label}: 4 Quartale nötig, {len(quarters)} vorhanden")
    quarters = sorted(quarters, key=lambda q: q["period_end"])
    first, last = quarters[0], quarters[-1]
    days = (last["period_end"] - first["period_end"]).days
    if not 240 <= days <= 300:    # Q1-Ende bis Q4-Ende sind rund 9 Monate (ca. 273 Tage)
        raise IncompleteYear(f"{label}: Quartale liegen nicht direkt hintereinander ({days} Tage)")

    statement_type = last["statement_type"]
    if statement_type in STOCK_TYPES:
        values = dict(last["data"])
    elif statement_type in FLOW_TYPES:
        values = {}
        for key in last["data"]:
            if key in NOT_SUMMABLE:
                continue
            if key in LAST_QUARTER_FIELDS:
                values[key] = last["data"].get(key)
            elif key in FIRST_QUARTER_FIELDS:
                values[key] = first["data"].get(key)
            else:
                values[key] = sum_or_none([q["data"].get(key) for q in quarters])
    else:
        raise ValueError(f"{statement_type!r} lässt sich nicht zu Jahreswerten zusammenfassen")

    return FiscalYear(
        ticker=last["ticker"],
        statement_type=statement_type,
        label=label,
        period_start=first["period_end"],
        period_end=last["period_end"],
        values=values,
        currency=last.get("currency"),
    )


def fiscal_year(quarters: list[dict], year: int) -> FiscalYear:
    """Geschäftsjahr aus Q1–Q4 desselben Geschäftsjahres."""
    periods = {q["period"] for q in quarters}
    missing = [p for p in QUARTERS if p not in periods]
    if missing:
        raise IncompleteYear(f"GJ {year}: es fehlen {', '.join(missing)}")
    return combine_quarters(quarters, f"GJ {year}")


def trailing_twelve_months(quarters: list[dict]) -> FiscalYear:
    """TTM: die letzten vier Quartale, egal zu welchem Geschäftsjahr sie gehören."""
    end = max(q["period_end"] for q in quarters) if quarters else None
    label = f"TTM bis {end:%d.%m.%Y}" if end else "TTM"
    return combine_quarters(quarters, label)


def all_fiscal_years(quarters: list[dict]) -> tuple[list[FiscalYear], list[int]]:
    """Alle vollständigen Geschäftsjahre aus einer Liste von Quartalen.
    Rückgabe: (Geschäftsjahre aufsteigend, Jahre, die wegen fehlender Quartale übersprungen wurden)."""
    by_year: dict[int, list[dict]] = {}
    for quarter in quarters:
        by_year.setdefault(quarter["fiscal_year"], []).append(quarter)
    years, incomplete = [], []
    for year in sorted(by_year):
        try:
            years.append(fiscal_year(by_year[year], year))
        except IncompleteYear:
            incomplete.append(year)
    return years, incomplete