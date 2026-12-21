"""Tests zu Modell 2.8.0: Dauerwachstum gleich dem risikolosen Zins, gleitende Kapitalkosten, Marketing als Investition
und kassenbereinigtes Beta. Jede Änderung hat einen Schalter; ohne Schalter bleibt der WI-Rechenweg unverändert."""

from dataclasses import replace

import pytest

from app.domain.beta import unlever
from app.domain.check_valuation import APPLE, ICR_2024, JPM
from app.domain.valuation import (COST_GLIDE_FROM, FORECAST_YEARS, MARKETING_LIFE_YEARS, discount_factors, research_asset,
                                  value_fcfe, value_fcff)


# --------------------------------------------------------------------------- Dauerwachstum = Zins


def test_stable_growth_is_the_risk_free_rate_when_switched_on():
    wi = value_fcff(APPLE, ICR_2024)
    rf = value_fcff(replace(APPLE, stable_growth_is_rf=True), ICR_2024)
    assert wi.computed["g_stable"] == pytest.approx(min(APPLE.risk_free_rate, wi.computed["g_start"]))
    assert rf.computed["g_stable"] == pytest.approx(APPLE.risk_free_rate)
    assert rf.terminal["growth"] == pytest.approx(APPLE.risk_free_rate)


def test_stable_growth_is_the_risk_free_rate_even_without_start_growth():
    """Bei Startwachstum 0 gilt im WI-Rechenweg 0 %; mit dem Schalter der Zins (Damodaran-Standard)."""
    flat = replace(APPLE, ebit=APPLE.ebit * 0.5, rd_expense=0.0)
    wi = value_fcff(flat, ICR_2024).computed
    on = value_fcff(replace(flat, stable_growth_is_rf=True), ICR_2024).computed
    assert on["g_stable"] == pytest.approx(flat.risk_free_rate)
    assert on["g_stable"] >= wi["g_stable"]


def test_fcfe_stable_growth_switch():
    on = value_fcfe(replace(JPM, stable_growth_is_rf=True)).computed
    assert on["g_stable"] == pytest.approx(JPM.risk_free_rate)


# --------------------------------------------------------------------------- gleitende Kapitalkosten


def test_discount_factors_without_glide_are_the_wi_formula():
    assert discount_factors(0.09, 0.07) == [(1.09) ** year for year in range(1, FORECAST_YEARS + 1)]


def test_discount_factors_glide_from_year_six_to_the_stable_rate():
    factors = discount_factors(0.09, 0.07, glide=True)
    assert factors[:COST_GLIDE_FROM] == pytest.approx([1.09 ** year for year in range(1, COST_GLIDE_FROM + 1)])
    rates = [factors[0] - 1] + [factors[i] / factors[i - 1] - 1 for i in range(1, FORECAST_YEARS)]
    assert rates[5:] == pytest.approx([0.086, 0.082, 0.078, 0.074, 0.07])     # Jahr 6 bis 10: gleich große Schritte
    assert rates[:5] == pytest.approx([0.09] * 5)


def test_gliding_to_a_lower_stable_rate_raises_the_value():
    plain = value_fcff(APPLE, ICR_2024)
    glide = value_fcff(replace(APPLE, glide_cost_of_capital=True), ICR_2024)
    assert glide.computed["wacc_stable"] < glide.computed["wacc"]
    assert glide.intrinsic_value > plain.intrinsic_value
    assert glide.projection[-1].discount_factor < plain.projection[-1].discount_factor
    # Der Terminal Value wird mit dem Faktor des Jahres 10 abgezinst
    assert glide.terminal["present_value"] == pytest.approx(glide.terminal["terminal_value"]
                                                            / glide.projection[-1].discount_factor)


def test_glide_applies_to_the_equity_path_too():
    plain, glide = value_fcfe(JPM), value_fcfe(replace(JPM, glide_cost_of_capital=True))
    assert glide.computed["glide"] and not plain.computed["glide"]
    assert glide.projection[-1].discount_factor != plain.projection[-1].discount_factor
    assert glide.projection[0].discount_factor == pytest.approx(plain.projection[0].discount_factor)


# --------------------------------------------------------------------------- Marketing als Investition


def test_marketing_is_capitalized_like_research():
    x = replace(APPLE, mk_expense=10_000, mk_amortization=6_000, mk_asset_prev=15_000)
    plain, adjusted = value_fcff(APPLE, ICR_2024).computed, value_fcff(x, ICR_2024).computed
    assert adjusted["mk_net"] == 4_000
    assert adjusted["intangible_net"] == adjusted["rd_net"] + 4_000
    assert adjusted["invested_capital"] == plain["invested_capital"] + 15_000
    assert adjusted["fcff"] == pytest.approx(plain["fcff"])                         # Gewinn und Reinvestition steigen gleich
    assert adjusted["after_tax_ebit_adjusted"] == pytest.approx(plain["after_tax_ebit_adjusted"] + 4_000)
    assert adjusted["reinvestment_adjusted"] == pytest.approx(plain["reinvestment_adjusted"] + 4_000)


def test_without_marketing_nothing_changes():
    assert value_fcff(replace(APPLE, mk_life=MARKETING_LIFE_YEARS), ICR_2024).computed["mk_net"] == 0


def test_marketing_asset_uses_the_short_life():
    asset, amortization = research_asset([100, 100, 100, 100], MARKETING_LIFE_YEARS)
    assert asset == pytest.approx(100 * (3 + 2 + 1) / 3)
    assert amortization == pytest.approx(300 / 3)


# --------------------------------------------------------------------------- kassenbereinigtes Beta


def test_cash_correction_raises_the_business_beta():
    """Beta der operativen Geschäfte = unverschuldetes Beta ÷ (1 − Kasse ÷ Unternehmenswert)."""
    unlevered = unlever(1.2, 0.25, 0.21)
    assert unlevered / (1 - 0.20) == pytest.approx(unlevered * 1.25)
    assert unlevered / (1 - 0.0) == pytest.approx(unlevered)


def test_wi_check_still_holds_without_the_switches():
    assert value_fcff(APPLE, ICR_2024).intrinsic_value == pytest.approx(92.71, rel=0.001)
    assert value_fcfe(JPM).intrinsic_value == pytest.approx(323.08, rel=0.001)


# --------------------------------------------------------------------------- Datenregel für Marketing (2.8.1, 2.8.2)


def test_marketing_counts_only_with_a_complete_positive_series():
    from app.pipeline.inputs import marketing_series
    full = [10.0] * 8
    assert marketing_series(full) == full                                   # lückenlos über Nutzungsdauer + 5 Jahre
    assert marketing_series([10.0] * 7) == [0.0] * 7                        # zu kurz: sonst zählt das ganze Jahr als Netto-Investition
    assert marketing_series([10.0, 10.0, 0.0] + [10.0] * 5) == [0.0] * 8    # Lücke (Sysco)
    assert marketing_series([-5.0] + [10.0] * 7) == [0.0] * 8               # negativer Wert (GE) ist ein Datenfehler
    assert marketing_series([10.0] * 8 + [0.0] * 3) == [10.0] * 8 + [0.0] * 3             # ältere Jahre dürfen fehlen
