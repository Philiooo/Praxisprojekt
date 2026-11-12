"""Tests des Investment-Checks: Ampelgrenzen und Gesamturteil (app/domain/scorecard.py)."""

import pytest

from app.domain.scorecard import (GREEN, GREY, RED, YELLOW, Check, cagr, rate_growth, rate_payout, rate_peers,
                                  rate_profitability, rate_stability, rate_valuation, verdict)


def test_cagr():
    """100 -> 121 in zwei Jahren sind 10 % pro Jahr; bei nicht positiven Werten ist CAGR nicht definiert."""
    assert cagr(100, 121, 2) == pytest.approx(0.10)
    assert cagr(-5, 10, 3) is None
    assert cagr(100, 0, 3) is None


def test_valuation_light_follows_wi_table():
    """Gleiche Grenzen wie WI Tab. 6.3: ab +20 % grün, unter −20 % rot."""
    assert rate_valuation(0.20) == GREEN
    assert rate_valuation(0.05) == YELLOW
    assert rate_valuation(-0.20) == YELLOW
    assert rate_valuation(-0.494) == RED


def test_growth_profitability_stability():
    assert rate_growth(0.08, 0.05, 0.04) == GREEN           # Umsatz und Cashflow wachsen schneller als g
    assert rate_growth(0.076, 0.003, 0.0402) == YELLOW      # Apple 2024: Umsatz ja, Free Cashflow kaum
    assert rate_growth(-0.01, 0.10, 0.0) == RED
    assert rate_growth(None, None, 0.0) == GREY
    assert rate_profitability(0.72, 0.096) == GREEN
    assert rate_profitability(0.10, 0.096) == YELLOW        # knapp über den Kapitalkosten
    assert rate_profitability(0.05, 0.096) == RED
    assert rate_stability("AAA") == GREEN
    assert rate_stability("Aaa/AAA") == GREEN               # Schreibweise älterer Tabellen
    assert rate_stability("BBB") == YELLOW
    assert rate_stability("BB+") == RED


def test_payout_and_peers():
    assert rate_payout(400, 444) == GREEN
    assert rate_payout(488, 444) == YELLOW                  # 110 % des Free Cashflows
    assert rate_payout(600, 444) == RED
    assert rate_payout(10, -5) == RED
    assert rate_peers(4, 5) == GREEN
    assert rate_peers(2, 5) == YELLOW
    assert rate_peers(1, 5) == RED
    assert rate_peers(0, 0) == GREY


def test_verdict_separates_price_and_quality():
    """Ein ausgezeichnetes Unternehmen ist bei rotem Preis trotzdem kein Kauf."""
    quality = [Check(n, GREEN, "", "") for n in ("Wachstum", "Profitabilität", "Stabilität", "Branche")]
    expensive = [Check("Bewertung", RED, "", "")] + quality
    cheap = [Check("Bewertung", GREEN, "", "")] + quality
    weak = [Check("Bewertung", GREEN, "", ""), Check("Wachstum", RED, "", "")]
    assert verdict(expensive).startswith("Ausgezeichnetes Unternehmen – aber")
    assert verdict(cheap).startswith("Attraktiv")
    assert verdict(weak).startswith("Günstig bewertet – aber")