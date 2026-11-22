"""Systematischer Rückblick: Taugt die Abweichung zwischen fairem Wert und Kurs als Signal?

Reine Statistik ohne Datenbank. Eingabe sind Punkte mit dem Ergebnis einer Bewertung und der Rendite danach:
    {"year": 2019, "ticker": "AAPL", "path": "FCFF", "difference": 0.26, "excess": 0.12}
difference = fairer Wert ÷ Kurs − 1 am Stichtag, excess = Rendite der Aktie − Rendite des S&P 500 im Jahr danach.

Ausgewertet wird je Jahr (nicht überlappende Zeiträume):
- Quintile: Die Unternehmen eines Jahres werden nach der Abweichung sortiert und in fünf gleich große Gruppen
  geteilt (Q1 = laut Modell am stärksten unterbewertet). Schlägt Q1 den Markt häufiger als Q5?
- Indikation (WI Tab. 6.3): Mehrrendite je Stufe „Kaufen“ … „Nicht kaufen“.
- Rangkorrelation nach Spearman zwischen Abweichung und Mehrrendite, je Jahr: +1 = je günstiger laut Modell,
  desto besser lief die Aktie; 0 = kein Zusammenhang.
"""

import statistics

from app.domain.valuation import SIGNAL_THRESHOLD

QUINTILES = 5
SIGNALS = ("Kaufen", "Halten (unterbewertet)", "Halten (überbewertet)", "Nicht kaufen")


def signal_of(difference: float) -> str:
    """Vierstufige Indikation wie investment_signal, in Kurzform."""
    if difference >= SIGNAL_THRESHOLD:
        return SIGNALS[0]
    if difference >= 0:
        return SIGNALS[1]
    if difference >= -SIGNAL_THRESHOLD:
        return SIGNALS[2]
    return SIGNALS[3]


def ranks(values: list[float]) -> list[float]:
    """Rangplätze 1 … n; gleiche Werte bekommen den mittleren Rang."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    result = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            result[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return result


def spearman(x: list[float], y: list[float]) -> float | None:
    """Rangkorrelation: Pearson-Korrelation der Rangplätze. None bei weniger als drei Werten oder ohne Streuung."""
    if len(x) != len(y) or len(x) < 3:
        return None
    rx, ry = ranks(x), ranks(y)
    mx, my = statistics.fmean(rx), statistics.fmean(ry)
    sxy = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    sxx, syy = sum((a - mx) ** 2 for a in rx), sum((b - my) ** 2 for b in ry)
    return sxy / (sxx * syy) ** 0.5 if sxx and syy else None


def quintile_of(points: list[dict]) -> list[int]:
    """Quintil je Punkt (1 = höchste Abweichung, also laut Modell am günstigsten). Gleich große Gruppen nach Rang."""
    order = sorted(range(len(points)), key=lambda i: points[i]["difference"], reverse=True)
    result = [0] * len(points)
    for position, i in enumerate(order):
        result[i] = position * QUINTILES // len(points) + 1
    return result


def group_stats(excess: list[float]) -> dict:
    """Anzahl, mittlere und mittlere (Median) Mehrrendite, Anteil mit positiver Mehrrendite."""
    if not excess:
        return {"n": 0, "mean": None, "median": None, "hit_rate": None}
    return {"n": len(excess), "mean": statistics.fmean(excess), "median": statistics.median(excess),
            "hit_rate": sum(e > 0 for e in excess) / len(excess)}


def summarize(points: list[dict]) -> dict:
    """Auswertung über alle Jahre: Quintile, Indikation, Rangkorrelation je Jahr."""
    by_quintile = {q: [] for q in range(1, QUINTILES + 1)}
    by_signal = {s: [] for s in SIGNALS}
    correlations = {}
    for year in sorted({p["year"] for p in points}):
        year_points = [p for p in points if p["year"] == year]
        if len(year_points) >= QUINTILES:
            for p, q in zip(year_points, quintile_of(year_points)):
                by_quintile[q].append(p["excess"])
        correlations[year] = spearman([p["difference"] for p in year_points], [p["excess"] for p in year_points])
        for p in year_points:
            by_signal[signal_of(p["difference"])].append(p["excess"])
    valid = [c for c in correlations.values() if c is not None]
    return {
        "quintiles": {q: group_stats(e) for q, e in by_quintile.items()},
        "signals": {s: group_stats(e) for s, e in by_signal.items()},
        "correlation_by_year": correlations,
        "correlation_mean": statistics.fmean(valid) if valid else None,
        "years_positive": sum(c > 0 for c in valid),
        "years": len(valid),
        "n": len(points),
    }