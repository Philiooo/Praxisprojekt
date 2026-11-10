"""Beta per Regression (CAPM-Beta, WI Kap. 3.3): Monatsrenditen der Aktie gegen den S&P 500.

Verfahren: Schlusskurs am letzten Handelstag jedes Monats, daraus Monatsrenditen, die letzten 60 vollständigen
Monate vor dem Stichtag, Kleinste-Quadrate-Regression Aktienrendite = a + Beta × Indexrendite.
Beide Kursreihen ohne Dividenden (Kursindex ^GSPC, Aktien-Schlusskurs), damit sie zueinander passen.
Reine Rechenlogik ohne Datenbank.
"""

import math
from dataclasses import dataclass
from datetime import datetime

BETA_MONTHS = 60          # Damodaran: 2–5 Jahre; hier 5 Jahre Monatsdaten
BETA_MIN_MONTHS = 36      # weniger Monate -> keine Regression, Profil-Beta als Ersatz


@dataclass(frozen=True)
class BetaEstimate:
    beta: float
    standard_error: float     # Standardfehler der Steigung
    r_squared: float          # Anteil der Schwankung, den der Markt erklärt
    months: int


def month_end_closes(prices: list[dict], before: datetime) -> dict[int, float]:
    """Letzter Schlusskurs je Monat, nur vollständige Monate vor dem Monat des Stichtags.
    Schlüssel = Monatsnummer (Jahr × 12 + Monat), damit Lücken erkennbar sind."""
    current = before.year * 12 + before.month
    closes = {}
    for p in prices:                                   # chronologisch: der letzte Kurs des Monats gewinnt
        month = p["date"].year * 12 + p["date"].month
        if month < current and p.get("close"):
            closes[month] = p["close"]
    return closes


def monthly_returns(closes: dict[int, float]) -> dict[int, float]:
    """Rendite je Monat; nur wenn der Vormonat vorhanden ist (keine Rendite über Lücken hinweg)."""
    return {m: closes[m] / closes[m - 1] - 1 for m in closes if m - 1 in closes}


def estimate_beta(stock_prices: list[dict], index_prices: list[dict], day: datetime,
                  months: int = BETA_MONTHS) -> BetaEstimate | None:
    """Regression der letzten `months` gemeinsamen Monatsrenditen. None, wenn zu wenige Monate vorliegen."""
    stock = monthly_returns(month_end_closes(stock_prices, day))
    market = monthly_returns(month_end_closes(index_prices, day))
    common = sorted(set(stock) & set(market))[-months:]
    n = len(common)
    if n < BETA_MIN_MONTHS:
        return None
    x = [market[m] for m in common]
    y = [stock[m] for m in common]
    x_mean, y_mean = sum(x) / n, sum(y) / n
    sxx = sum((a - x_mean) ** 2 for a in x)
    if sxx == 0:
        return None
    beta = sum((a - x_mean) * (b - y_mean) for a, b in zip(x, y)) / sxx
    alpha = y_mean - beta * x_mean
    residuals = [b - alpha - beta * a for a, b in zip(x, y)]
    ss_res = sum(r ** 2 for r in residuals)
    ss_tot = sum((b - y_mean) ** 2 for b in y)
    standard_error = math.sqrt(ss_res / (n - 2) / sxx)
    r_squared = 1 - ss_res / ss_tot if ss_tot else 0.0
    return BetaEstimate(beta, standard_error, r_squared, n)