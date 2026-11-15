"""Automatische Tests der Rechenlogik. Aufruf: python -m pytest app/tests -q

Die Tests brauchen keine Datenbank: Sie prüfen die reinen Funktionen aus app.domain und die
Stichtags- und Rückblick-Regeln aus app.pipeline mit festen bzw. konstruierten Eingaben.
"""

import math
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from app.domain.beta import estimate_beta, monthly_returns
from app.domain.check_valuation import APPLE, ICR_2024, JPM
from app.domain.fiscal_year import IncompleteYear, fiscal_year
from app.domain.index_membership import members_at
from app.domain.valuation import (MAX_START_GROWTH, MIN_STABLE_GROWTH, ValuationError, cap_start_growth,
                                  effective_tax_rate, free_cash_flow_to_firm, investment_signal, value_fcfe,
                                  value_fcff)
from app.pipeline.history import backtest
from app.pipeline.inputs import known_at

UTC = timezone.utc


# --------------------------------------------------------------------------- WI-Abgleich


def test_apple_fcff_matches_wi_project():
    """Apple zum 16.10.2024: 92,71 $ laut WI Tab. 7.5 (Toleranz 0,1 % wegen Rundung im WI-Projekt)."""
    v = value_fcff(APPLE, ICR_2024)
    assert v.path == "FCFF"
    assert v.intrinsic_value == pytest.approx(92.71, rel=0.001)


def test_jpmorgan_fcfe_matches_wi_project():
    """JPMorgan: 323,08 $ laut WI Tab. 8.5 (Toleranz 0,1 %)."""
    v = value_fcfe(JPM)
    assert v.path == "FCFE"
    assert v.intrinsic_value == pytest.approx(323.08, rel=0.001)


# --------------------------------------------------------------------------- gemeinsame Formeln


def test_fcff_helper_equals_valuation():
    """Die FCFF-Formel steht nur in free_cash_flow_to_firm; die Bewertung muss denselben Wert liefern."""
    helper = free_cash_flow_to_firm(APPLE.ebit, APPLE.income_tax_expense, APPLE.income_before_tax,
                                    APPLE.capex, APPLE.depreciation_amortization, APPLE.delta_working_capital)
    assert helper["fcff"] == pytest.approx(value_fcff(APPLE, ICR_2024).computed["fcff"])


# --------------------------------------------------------------------------- Grenzfälle Steuersatz


def test_tax_rate_above_100_percent_is_capped():
    rate, note = effective_tax_rate(income_tax_expense=150, income_before_tax=100)
    assert rate == 0.99
    assert note is not None


def test_negative_tax_rate_is_capped_at_zero():
    rate, note = effective_tax_rate(income_tax_expense=-10, income_before_tax=100)
    assert rate == 0.0
    assert note is not None


def test_income_before_tax_not_positive_raises():
    with pytest.raises(ValuationError):
        value_fcff(replace(APPLE, income_before_tax=0), ICR_2024)


# --------------------------------------------------------------------------- Wachstum


def test_start_growth_of_50_percent_is_capped():
    notes = []
    growth, source = cap_start_growth(0.50, "fundamental", notes)
    assert growth == MAX_START_GROWTH == 0.15
    assert source == "fundamental, begrenzt"
    assert len(notes) == 1


def test_fcff_valuation_applies_growth_cap():
    """Hohe Reinvestition -> fundamentales Wachstum über 15 %; die Bewertung muss es begrenzen und darauf hinweisen."""
    v = value_fcff(replace(APPLE, capex=60_000), ICR_2024)
    assert v.computed["g_fundamental"] > MAX_START_GROWTH
    assert v.computed["g_start"] == MAX_START_GROWTH
    assert any("begrenzt" in note for note in v.notes)


def test_fcfe_valuation_applies_growth_cap():
    """Keine Ausschüttung -> Wachstum = ROE (rund 17 %); die Bewertung muss es auf 15 % begrenzen."""
    v = value_fcfe(replace(JPM, dividends_paid=0, net_share_repurchases=0))
    assert v.computed["g_fundamental"] > MAX_START_GROWTH
    assert v.computed["g_start"] == MAX_START_GROWTH
    assert any("begrenzt" in note for note in v.notes)


# --------------------------------------------------------------------------- Indikation (Tab. 6.3)


def test_investment_signal_four_levels():
    assert investment_signal(0.25).startswith("Kaufen")
    assert investment_signal(0.20).startswith("Kaufen")                 # Grenze gehört zu „Kaufen“
    assert investment_signal(0.05) == "Beobachten/Halten – leicht unterbewertet"
    assert investment_signal(-0.05) == "Beobachten/Halten – leicht überbewertet"
    assert investment_signal(-0.20) == "Beobachten/Halten – leicht überbewertet"
    assert investment_signal(-0.25).startswith("Nicht kaufen")


# --------------------------------------------------------------------------- Stichtagsregel


def test_apple_quarter_unknown_on_valuation_date():
    """Das Apple-Quartal bis 28.09.2024 (Bericht eingereicht am 01.11.2024) gilt am 16.10.2024 als unbekannt,
    das Quartal bis 29.06.2024 (eingereicht am 02.08.2024) als bekannt. Ohne Einreichungsdatum oder bei einem
    unplausiblen Datum gilt die Ersatzregel: 45 Tage nach Quartalsende."""
    day = datetime(2024, 10, 16, tzinfo=UTC)
    september = {"period_end": datetime(2024, 9, 28, tzinfo=UTC), "filing_date": datetime(2024, 11, 1, tzinfo=UTC)}
    june = {"period_end": datetime(2024, 6, 29, tzinfo=UTC), "filing_date": datetime(2024, 8, 2, tzinfo=UTC)}
    assert known_at(september) > day
    assert known_at(june) <= day
    assert known_at(september) <= datetime(2024, 11, 15, tzinfo=UTC)
    without_date = {"period_end": datetime(2024, 9, 28, tzinfo=UTC), "filing_date": None}
    assert known_at(without_date) == datetime(2024, 11, 12, tzinfo=UTC)          # 28.09. + 45 Tage
    same_day = {"period_end": datetime(1990, 9, 30, tzinfo=UTC), "filing_date": datetime(1990, 9, 30, tzinfo=UTC)}
    assert known_at(same_day) == datetime(1990, 11, 14, tzinfo=UTC)              # unplausibel -> Ersatzregel


# --------------------------------------------------------------------------- Beta-Regression


def monthly_prices(returns: list[float], start: datetime) -> list[dict]:
    """Ein Schlusskurs je Monat (am 28.), beginnend bei 100, chronologisch."""
    prices, close = [], 100.0
    year, month = start.year, start.month
    for r in [0.0] + returns:
        close *= 1 + r
        prices.append({"date": datetime(year, month, 28, tzinfo=UTC), "close": close})
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return prices


def test_beta_regression_recovers_known_beta():
    """Aktie schwankt genau 1,5-mal so stark wie der Markt -> Beta 1,5, kein Restfehler, 60 Monate."""
    market_returns = [0.04 * math.sin(i * 1.7) + 0.01 * math.cos(i * 0.3) for i in range(80)]
    index = monthly_prices(market_returns, datetime(2018, 1, 1, tzinfo=UTC))
    stock = monthly_prices([1.5 * r for r in market_returns], datetime(2018, 1, 1, tzinfo=UTC))
    estimate = estimate_beta(stock, index, datetime(2024, 10, 16, tzinfo=UTC))
    assert estimate is not None
    assert estimate.beta == pytest.approx(1.5)
    assert estimate.months == 60
    assert estimate.r_squared == pytest.approx(1.0)
    assert estimate.standard_error == pytest.approx(0.0, abs=1e-9)


def test_beta_needs_enough_months_and_skips_gaps():
    """Weniger als 36 Monate -> kein Beta. Über eine Datenlücke hinweg wird keine Rendite gebildet."""
    returns = [0.01 * (-1) ** i for i in range(30)]
    index = monthly_prices(returns, datetime(2022, 1, 1, tzinfo=UTC))
    assert estimate_beta(index, index, datetime(2024, 10, 16, tzinfo=UTC)) is None
    # Monate als Zahl (Jahr × 12 + Monat): Monat 3 fehlt -> für Monat 4 gibt es keine Rendite
    assert set(monthly_returns({1: 100.0, 2: 110.0, 4: 120.0})) == {2}


# --------------------------------------------------------------------------- Rückblick


def test_backtest_uses_price_one_year_after_valuation_date():
    day = datetime(2023, 1, 16, tzinfo=UTC)
    rows = [{"date": day, "fair_value": 110.0, "price": 100.0}]
    prices = [{"date": day, "close": 100.0},
              {"date": day + timedelta(days=200), "close": 120.0},
              {"date": day + timedelta(days=365), "close": 130.0},      # genau ein Jahr später
              {"date": day + timedelta(days=400), "close": 150.0}]      # danach: darf nicht zählen
    points = backtest(rows, prices)
    assert len(points) == 1
    assert points[0]["model"] == pytest.approx(0.10)
    assert points[0]["next_year"] == pytest.approx(0.30)

# --------------------------------------------------------------------------- Untergrenze Dauerwachstum


def test_negative_growth_is_not_carried_into_terminal_value():
    shrinking = replace(APPLE, capex=0.0, delta_working_capital=0.0,     # keine Reinvestition -> fundamental <= 0
                        revenue_prev=APPLE.revenue / 0.9)                # Umsatz −10 % -> historisch negativ
    v = value_fcff(shrinking, ICR_2024)
    assert v.computed["g_start"] < 0
    assert v.computed["g_stable"] == MIN_STABLE_GROWTH
    assert any("angehoben" in note for note in v.notes)


# --------------------------------------------------------------------------- Geschäftsjahre und Indexmitglieder


def quarter(end: datetime, period: str, revenue: float, shares: float = 100.0) -> dict:
    return {"ticker": "TEST", "statement_type": "income_statement", "period": period, "fiscal_year": 2024,
            "period_end": end, "data": {"revenue": revenue, "weightedAverageShsOutDil": shares, "eps": 1.0}}


def test_fiscal_year_sums_flows_but_not_share_count():
    quarters = [quarter(datetime(2024, 3, 31, tzinfo=UTC), "Q1", 10, 100),
                quarter(datetime(2024, 6, 30, tzinfo=UTC), "Q2", 20, 101),
                quarter(datetime(2024, 9, 30, tzinfo=UTC), "Q3", 30, 102),
                quarter(datetime(2024, 12, 31, tzinfo=UTC), "Q4", 40, 103)]
    year = fiscal_year(quarters, 2024)
    assert year.values["revenue"] == 100                       # Stromgröße: Summe
    assert year.values["weightedAverageShsOutDil"] == 103      # Aktienanzahl: letztes Quartal
    assert "eps" not in year.values                            # Ergebnis je Aktie wird nicht addiert


def test_fiscal_year_with_missing_quarter_is_rejected():
    quarters = [quarter(datetime(2024, 3, 31, tzinfo=UTC), "Q1", 10),
                quarter(datetime(2024, 9, 30, tzinfo=UTC), "Q3", 30),
                quarter(datetime(2024, 12, 31, tzinfo=UTC), "Q4", 40)]
    with pytest.raises(IncompleteYear):
        fiscal_year(quarters, 2024)


def test_index_members_on_a_given_day():
    changes = [{"date": datetime(2020, 1, 1, tzinfo=UTC), "added": "NEW", "removed": None},
               {"date": datetime(2022, 1, 1, tzinfo=UTC), "added": None, "removed": "OLD"}]
    assert members_at(changes, datetime(2019, 6, 1, tzinfo=UTC)) == {"OLD"}          # NEW noch nicht, OLD schon
    assert members_at(changes, datetime(2021, 6, 1, tzinfo=UTC)) == {"NEW", "OLD"}
    assert members_at(changes, datetime(2023, 6, 1, tzinfo=UTC)) == {"NEW"}          # OLD wurde entfernt