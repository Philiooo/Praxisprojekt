"""Tests der Weiterentwicklung nach Damodaran (Modell 2.x): normalisiertes Basisjahr, kapitalisierte Forschung
und Entwicklung (Nutzungsdauer je Branche), gesetzlicher Steuersatz, stabile Phase, Bottom-up-Beta,
marktbereinigter Rückblick, Kapitalrendite bei negativem Kapital (2.4), zyklische Unternehmen (2.5),
Leasing und Minderheitsanteile (2.5.5), Wachstumsdeckel und Nicht-Banken (2.6.0),
Versorger/REITs im Dividendenmodell und Wachstumsunternehmen über den Umsatz (2.7.0)."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from app.domain.beta import beta_from_returns, peer_median, relever, unlever
from app.domain.check_valuation import APPLE, ICR_2024, JPM
from app.domain.cycle import Sensitivity, assess_cycle, margin_path, revenue_sensitivity, temporary_loss
from app.domain.rd_life import DAMODARAN_RD_GROUPS, DAMODARAN_RD_LIFE, FMP_TO_DAMODARAN, RD_LIFE_MAX, rd_life
from app.domain.valuation import (GROWTH_START_CAP, NON_BANK_GROUP, REIT_GROUP, UTILITY_GROUP, PastYear, dividend_group,
                                  uses_equity_path, ValuationError, classify, free_cash_flow_to_firm,
                                  interest_coverage, is_non_bank_financial, marginal_tax_rate, normalized_base,
                                  peer_group, research_asset, synthetic_rating, value_fcfe, value_fcff)
from app.pipeline.history import backtest

UTC = timezone.utc


def years(*rows: tuple[float, float, float]) -> list[PastYear]:
    """Hilfsfunktion: (Gewinn, Reinvestition, Kapital) je Jahr."""
    return [PastYear(f"Jahr {i}", *row) for i, row in enumerate(rows)]


# --------------------------------------------------------------------------- Normalisierung


def test_normalized_base_uses_sums_over_years():
    """Summe Reinvestition ÷ Summe Gewinn und Summe Gewinn ÷ Summe Kapital."""
    rate, ror = normalized_base(years((100, 30, 500), (80, 10, 500), (120, 50, 500)))
    assert rate == pytest.approx(90 / 300)
    assert ror == pytest.approx(300 / 1500)


def test_normalization_needs_three_years_and_uses_at_most_five():
    assert normalized_base(years((100, 30, 500), (80, 10, 500))) is None        # zu wenige Jahre
    assert normalized_base(None) is None
    assert normalized_base(years((-50, 0, 500), (20, 0, 500), (10, 0, 500))) is None   # Summe der Gewinne <= 0
    seven = years(*[(100, 20, 500)] * 5, (100, 900, 500), (100, 900, 500))      # Jahre 6 und 7 zählen nicht
    assert normalized_base(seven)[0] == pytest.approx(0.20)


def test_one_outlier_year_no_longer_decides_the_growth():
    """Ein Basisjahr mit ungewöhnlich hoher Reinvestition verliert durch die Normalisierung sein Gewicht."""
    calm = years((90_000, 9_000, 150_000), (90_000, 9_000, 150_000), (90_000, 9_000, 150_000),
                 (90_000, 9_000, 150_000), (90_000, 9_000, 150_000))
    outlier = [PastYear("Ausreißer", 90_000, 60_000, 150_000)] + calm[1:]
    g_calm = value_fcff(replace(APPLE, past_years=calm), ICR_2024).computed["g_start"]
    g_outlier = value_fcff(replace(APPLE, past_years=outlier), ICR_2024).computed["g_start"]
    assert g_calm == pytest.approx(0.06)                                        # 10 % Reinvestition × 60 % Rendite
    assert g_outlier == pytest.approx((60_000 + 4 * 9_000) / (5 * 150_000))     # 12,8 % statt 40 % im Einzeljahr
    assert value_fcff(replace(APPLE, past_years=outlier), ICR_2024).computed["g_source"].startswith(
        "fundamental, normalisiert")


def test_without_past_years_the_wi_calculation_is_unchanged():
    """Ohne die neuen Angaben rechnet das Modell exakt wie im WI-Projekt (Abgleich bleibt gültig)."""
    v = value_fcff(APPLE, ICR_2024)
    assert v.computed["normalized_years"] == 0
    assert v.computed["tax_rate_stable"] == v.computed["tax_rate"]
    assert v.computed["rd_net"] == 0
    assert v.intrinsic_value == pytest.approx(92.71, rel=0.001)


def test_fcfe_normalization():
    past = years((50_000, 20_000, 300_000), (40_000, 20_000, 300_000), (30_000, 5_000, 300_000))
    c = value_fcfe(replace(JPM, past_years=past)).computed
    assert c["equity_reinvestment_rate"] == pytest.approx(45 / 120)
    assert c["roe"] == pytest.approx(120 / 900)
    assert c["g_start"] == pytest.approx(45 / 900)


# --------------------------------------------------------------------------- Forschung und Entwicklung


def test_research_asset_and_amortization():
    """Nutzungsdauer 5 Jahre: Das laufende Jahr zählt voll, das Vorjahr zu 4/5 usw.; abgeschrieben wird je 1/5
    der fünf Vorjahre."""
    asset, amortization = research_asset([100, 100, 100, 100, 100, 100], life=5)
    assert asset == pytest.approx(100 * (1 + 0.8 + 0.6 + 0.4 + 0.2))
    assert amortization == pytest.approx(100)           # gleichbleibende F&E: Abschreibung = Aufwand
    asset, amortization = research_asset([200], life=5)  # keine Vorjahre bekannt
    assert (asset, amortization) == (200, 0)


def test_research_asset_reproduces_damodarans_example():
    """Beispiel aus Damodarans R&DConv.xls: Nutzungsdauer 10 Jahre, F&E des laufenden Jahres 4.755 und zehn Vorjahre."""
    rd = [4755, 4434, 4819, 4207, 4116, 3737, 3562, 3840, 4006, 4248, 4083]
    asset, amortization = research_asset(rd, life=10)
    assert asset == pytest.approx(23_686.60)
    assert amortization == pytest.approx(4_105.20)


def test_rd_life_by_industry():
    """Nutzungsdauer nach FMP-Branche (Damodaran, R&DConv.xls); Grobgruppe, wenn keine Einzelbranche passt."""
    assert rd_life("Consumer Electronics")[0] == 5          # Apple -> Electronics
    assert rd_life("Biotechnology")[0] == 10                # -> Drug
    assert rd_life("Software - Application")[0] == 3        # -> Computer Software & Svcs
    assert rd_life("Banks - Diversified")[0] == 2           # JPM -> Bank
    years, source = rd_life("Personal Products & Services")
    assert years == 2 and "Grobgruppe" in source


def test_rd_life_falls_back_to_the_default():
    assert rd_life(None) == (5, "Standardwert – keine Branche im Profil")
    assert rd_life("Unbekannte Branche")[0] == 5


def test_every_mapped_industry_exists_in_damodarans_table():
    assert len(DAMODARAN_RD_LIFE) == 98                     # Zeilen 2 bis 99 der Tabelle
    targets = set(DAMODARAN_RD_LIFE) | set(DAMODARAN_RD_GROUPS)
    assert all(name in targets for name in FMP_TO_DAMODARAN.values())
    assert RD_LIFE_MAX == 10


def test_capitalizing_research_leaves_fcff_unchanged():
    """F&E-Kapitalisierung erhöht Gewinn und Reinvestition um denselben Betrag – der FCFF bleibt gleich."""
    plain = free_cash_flow_to_firm(1_000, 200, 1_000, 150, 100, 20)
    adjusted = free_cash_flow_to_firm(1_000, 200, 1_000, 150, 100, 20, rd_net=80)
    assert adjusted["fcff"] == plain["fcff"]
    assert adjusted["after_tax_ebit_adjusted"] == plain["after_tax_ebit"] + 80
    assert adjusted["reinvestment_adjusted"] == plain["reinvestment"] + 80


def test_research_raises_capital_and_reinvestment_in_the_valuation():
    x = replace(APPLE, rd_expense=30_000, rd_amortization=20_000, rd_asset_prev=70_000)
    plain, adjusted = value_fcff(APPLE, ICR_2024).computed, value_fcff(x, ICR_2024).computed
    assert adjusted["invested_capital"] == plain["invested_capital"] + 70_000
    assert adjusted["fcff"] == pytest.approx(plain["fcff"])
    assert adjusted["reinvestment_rate_base"] > plain["reinvestment_rate_base"]   # Forschung zählt als Investition
    assert adjusted["roc_base"] < plain["roc_base"]                               # mehr Kapital -> geringere Rendite


def test_loss_year_counts_without_tax():
    year = free_cash_flow_to_firm(-500, 0, -600, 100, 80, 0, loss_without_tax=True)
    assert year["tax_rate"] == 0
    assert year["after_tax_ebit"] == -500


# --------------------------------------------------------------------------- Stabile Phase


def test_stable_return_is_capped_at_the_stable_wacc():
    """Modell 2.2 (WI 9.5.6): Überrendite der stabilen Phase am WACC der stabilen Phase messen."""
    wi = value_fcff(APPLE, ICR_2024).computed
    new = value_fcff(replace(APPLE, roc_cap_on_stable_wacc=True), ICR_2024).computed
    assert wi["roc_stable"] == pytest.approx(min(wi["roc"], wi["wacc"] + 0.05))          # WI-Rechenweg unverändert
    assert new["roc_stable"] == pytest.approx(min(new["roc"], new["wacc_stable"] + 0.05))
    assert new["reinvestment_rate_stable"] > wi["reinvestment_rate_stable"]              # niedrigere Rendite
    assert value_fcff(replace(APPLE, roc_cap_on_stable_wacc=True), ICR_2024).intrinsic_value < \
        value_fcff(APPLE, ICR_2024).intrinsic_value


# --------------------------------------------------------------------------- Bottom-up-Beta


def test_unlever_and_relever():
    """Beta 1,2 bei Schulden = 25 % des Eigenkapitals und 20 % Steuern -> unverschuldet 1,0; zurück wieder 1,2."""
    assert unlever(1.2, 0.25, 0.20) == pytest.approx(1.0)
    assert relever(1.0, 0.25, 0.20) == pytest.approx(1.2)
    assert relever(0.9, 0.0, 0.21) == pytest.approx(0.9)         # ohne Schulden: unverschuldet = verschuldet


def test_peer_median_needs_five_peers_and_ignores_outliers():
    assert peer_median([1.0, 1.1, 0.9, 1.2]) is None                # weniger als 5 Vergleichsunternehmen
    assert peer_median([0.8, 0.9, 1.0, 1.1, 5.0]) == pytest.approx(1.0)          # Ausreißer 5,0 ohne Wirkung
    assert peer_median([0.8, 0.9, 1.0, 1.1, 1.2, 1.3]) == pytest.approx(1.05)    # gerade Anzahl: Mitte


def test_beta_from_returns_uses_only_months_before_the_valuation_date():
    """Die Renditen stammen aus der ganzen Kurshistorie; Monate ab dem Stichtag dürfen das Beta nicht ändern."""
    day = datetime(2024, 10, 16, tzinfo=UTC)
    current = 2024 * 12 + 10
    market = {current - 80 + i: 0.04 * ((-1) ** i) + 0.001 * i for i in range(80)}
    stock = {m: 1.5 * r for m, r in market.items()}
    later = {current + i: 0.05 * ((-1) ** i) for i in range(12)}            # Zukunft: Aktie läuft gegen den Markt
    estimate = beta_from_returns({**stock, **{m: -r for m, r in later.items()}}, {**market, **later}, day)
    assert estimate.beta == pytest.approx(1.5)
    assert estimate.months == 60


# --------------------------------------------------------------------------- Steuersatz


def test_marginal_tax_rate_by_year():
    assert marginal_tax_rate(2017) == 0.35
    assert marginal_tax_rate(2018) == 0.21             # Tax Cuts and Jobs Act
    assert marginal_tax_rate(2024) == 0.21


def test_tax_rate_moves_from_effective_to_marginal():
    """Der Steuersatz läuft in zehn gleichen Schritten vom effektiven zum gesetzlichen Satz."""
    v = value_fcff(replace(APPLE, marginal_tax_rate=0.30), ICR_2024)
    effective = v.computed["tax_rate"]
    assert v.projection[4].tax_rate == pytest.approx(effective + (0.30 - effective) * 0.5)
    assert v.projection[9].tax_rate == pytest.approx(0.30)
    assert v.computed["tax_rate_stable"] == 0.30
    assert v.intrinsic_value < value_fcff(APPLE, ICR_2024).intrinsic_value       # höhere Steuern -> weniger Wert


# --------------------------------------------------------------------------- Rückblick


def test_backtest_compares_with_the_market():
    """Aktie +30 %, Markt +20 % im selben Jahr -> Mehrrendite +10 %-Punkte."""
    day = datetime(2023, 1, 16, tzinfo=UTC)
    rows = [{"date": day, "fair_value": 110.0, "price": 100.0}]
    prices = [{"date": day, "close": 100.0}, {"date": day + timedelta(days=365), "close": 130.0}]
    market = [{"date": day - timedelta(days=1), "close": 4_000.0}, {"date": day + timedelta(days=365), "close": 4_800.0}]
    point = backtest(rows, prices, market)[0]
    assert point["market"] == pytest.approx(0.20)
    assert point["excess"] == pytest.approx(0.10)


def test_negative_capital_roc_from_margin_times_industry_sales_to_capital():
    """Modell 2.4: Kapital <= 0 -> Kapitalrendite = eigene Marge × Umsatz ÷ Kapital der Branche (Sales to Capital)."""
    negative = replace(APPLE, equity_prev=-200_000)
    with pytest.raises(ValuationError, match="keine Branche"):
        value_fcff(negative, ICR_2024)
    v = value_fcff(replace(negative, sales_to_capital=1.5), ICR_2024)
    margin = v.computed["after_tax_ebit_adjusted"] / APPLE.revenue
    assert v.computed["roc_base"] == pytest.approx(margin * 1.5)
    assert v.computed["sales_to_capital"] == 1.5
    assert value_fcff(APPLE, ICR_2024).computed["sales_to_capital"] is None     # positives Kapital: unverändert


# --------------------------------------------------------------------------- Modell 2.5: zyklische Unternehmen

MARKET = [0.03, 0.04, 0.11, 0.12, -0.02, 0.04, 0.09, 0.06, 0.02, 0.02]         # Konjunktur, neuestes Jahr zuerst


def test_revenue_beta_measures_how_strongly_revenue_follows_the_economy():
    """Umsatz bewegt sich dreimal so stark wie die Konjunktur -> Beta 3, Korrelation 1. Gleichmäßiges Wachstum
    unabhängig von der Konjunktur (Wachstumsunternehmen) -> Beta nahe 0."""
    cyclical = revenue_sensitivity([3 * g - 0.05 for g in MARKET], MARKET)
    assert cyclical.beta == pytest.approx(3.0)
    assert cyclical.correlation == pytest.approx(1.0)
    growth = revenue_sensitivity([0.20, 0.22, 0.19, 0.21, 0.20, 0.22, 0.20, 0.21, 0.19, 0.20], MARKET)
    assert abs(growth.beta) < 0.5
    assert revenue_sensitivity([0.1] * 6, MARKET) is None                             # weniger als 7 Jahre


def test_cyclical_needs_high_revenue_beta_and_correlation_and_the_median_ignores_a_write_off_year():
    """Zyklisch: Umsatz-Beta >= 2,5 und Korrelation >= 0,5. Die Zielmarge ist der Median; ein Jahr mit hoher
    Abschreibung (−200 %) verschiebt ihn kaum."""
    margins = [0.40, 0.45, 0.30, 0.05, 0.02, 0.25, 0.20, -2.00, 0.15, 0.35]
    cycle = assess_cycle(margins, Sensitivity(4.0, 0.8, 10))
    assert cycle.cyclical
    assert cycle.median_margin == pytest.approx(0.225)
    assert not assess_cycle(margins, Sensitivity(1.2, 0.8, 10)).cyclical           # Umsatz folgt kaum stärker
    assert not assess_cycle(margins, Sensitivity(4.0, 0.3, 10)).cyclical           # schwankt, aber nicht mit
    assert not assess_cycle(margins, None).cyclical                                 # Umsatz-Beta nicht bestimmbar


def test_cycle_needs_seven_years_and_a_positive_median():
    high = Sensitivity(4.0, 0.8, 10)
    assert assess_cycle([0.40, 0.05, 0.30, 0.02, 0.35, 0.10], high) is None                  # nur 6 Jahre
    assert not assess_cycle([-0.10, 0.05, -0.30, 0.02, -0.05, 0.10, -0.20], high).cyclical   # im Mittel Verlust


def test_margin_moves_to_the_cycle_margin_in_three_years():
    assert margin_path(0.40, None, 5) == 0.40                                          # nicht zyklisch: unverändert
    assert margin_path(0.40, 0.25, 1) == pytest.approx(0.35)
    assert margin_path(0.40, 0.25, 3) == pytest.approx(0.25)
    assert margin_path(0.40, 0.25, 10) == pytest.approx(0.25)


def test_boom_margin_above_the_cycle_lowers_the_value():
    """Modell 2.5: Liegt die heutige Marge über dem Zyklus-Median, sinkt der faire Wert; gleiche Marge -> gleicher Wert."""
    margin = APPLE.ebit / APPLE.revenue
    base = value_fcff(APPLE, ICR_2024)
    assert value_fcff(replace(APPLE, cycle_margin=margin), ICR_2024).intrinsic_value == pytest.approx(base.intrinsic_value)
    lower = value_fcff(replace(APPLE, cycle_margin=margin * 0.7), ICR_2024)
    assert lower.intrinsic_value < base.intrinsic_value
    assert lower.computed["ebit_margin_stable"] == pytest.approx(margin * 0.7)


def test_cyclical_companies_normalize_over_ten_years():
    """Modell 2.5: Zyklische Unternehmen nehmen für Reinvestition und Rendite den Median über 10 Jahre (ganzer Zyklus),
    alle anderen weiter die Summen über 5. Ein Krisenjahr verzerrt den Median nicht."""
    past = years(*[(100.0, 30.0, 500.0)] * 4 + [(-150.0, 90.0, 500.0)] + [(100.0, 30.0, 500.0)] * 5)
    margin = APPLE.ebit / APPLE.revenue
    five = value_fcff(replace(APPLE, past_years=past), ICR_2024)
    ten = value_fcff(replace(APPLE, past_years=past, cycle_margin=margin), ICR_2024)
    assert five.computed["normalized_years"] == 5 and ten.computed["normalized_years"] == 10
    assert five.computed["reinvestment_rate"] == pytest.approx(210 / 250)
    assert ten.computed["reinvestment_rate"] == pytest.approx(0.3)          # Median der Gewinnjahre: 30 ÷ 100
    assert ten.computed["roc"] == pytest.approx(0.2)                        # Median: 100 ÷ 500


def test_stable_return_is_at_least_the_cost_of_capital():
    """Modell 2.5 (Damodaran): Auf Dauer verdient ein Unternehmen mindestens seine Kapitalkosten. Liegt die eigene
    Rendite darunter, wird sie in der stabilen Phase angehoben; ohne den Schalter rechnet das Modell wie im WI."""
    weak = replace(APPLE, equity_prev=APPLE.equity_prev * 50)          # riesiges Kapital -> sehr niedrige Rendite
    without = value_fcff(weak, ICR_2024)
    assert without.computed["roc_stable"] < without.computed["wacc_stable"]
    floored = value_fcff(replace(weak, return_floor=True), ICR_2024)
    assert floored.computed["roc_stable"] == pytest.approx(floored.computed["wacc_stable"])
    assert floored.intrinsic_value > without.intrinsic_value
    assert value_fcff(replace(APPLE, return_floor=True), ICR_2024).intrinsic_value == pytest.approx(
        value_fcff(APPLE, ICR_2024).intrinsic_value)                     # hohe Rendite: unverändert


def test_negative_equity_value_is_set_to_zero():
    """Modell 2.8.3 (Damodaran): Schulden größer als Unternehmenswert + Kasse -> fairer Wert 0 $, Abweichung −100 %."""
    v = value_fcff(replace(APPLE, debt=APPLE.debt * 1000), ICR_2024)
    assert v.bridge["equity_value"] < 0                                  # rechnerischer Wert bleibt sichtbar
    assert v.intrinsic_value == 0
    assert v.difference_percent == pytest.approx(-1.0)
    assert any("Schulden übersteigen" in n for n in v.notes)


def test_temporary_loss_is_normalized_even_without_a_cycle():
    """Modell 2.5: Heute Verlust, im Median aber Gewinn (Intel 2024) -> vorübergehender Verlust, Marge normalisieren."""
    cycle = assess_cycle([-0.01, 0.05, 0.17, 0.26, 0.30, 0.31, 0.25, 0.28], Sensitivity(-0.6, -0.2, 8))
    assert not cycle.cyclical
    assert temporary_loss(cycle, -0.01)
    assert not temporary_loss(cycle, 0.05)                         # heute Gewinn: keine Normalisierung


def test_loss_year_with_normalized_margin_is_valued_without_tax():
    """Modell 2.5: Verlustjahr (vor Steuern und operativ) mit positivem Median -> keine Steuer im Basisjahr, die Marge
    läuft auf den Median, Rendite und Reinvestition kommen aus den Vorjahren. Ohne Normalisierung: Abbruch wie bisher."""
    loss = replace(APPLE, ebit=-0.02 * APPLE.revenue, income_before_tax=-0.03 * APPLE.revenue, income_tax_expense=0.0,
                   past_years=years(*[(100.0, 30.0, 500.0)] * 8))
    with pytest.raises(ValuationError, match="Ergebnis vor Steuern"):
        value_fcff(loss, ICR_2024)
    v = value_fcff(replace(loss, cycle_margin=0.25), ICR_2024)
    assert v.computed["tax_rate"] == 0
    assert v.computed["ebit_margin_stable"] == pytest.approx(0.25)
    assert v.intrinsic_value > 0
    with pytest.raises(ValuationError, match="keine normalisierbaren Vorjahre"):
        value_fcff(replace(loss, cycle_margin=0.25, past_years=None), ICR_2024)


# --------------------------------------------------------------------------- Modell 2.5.5: Leasing, Minderheiten


def test_lease_interest_is_added_back_to_ebit():
    """Leasingschulden stehen schon in den Schulden -> Zinsanteil (Leasing × (Zins + Aufschlag)) zurück ins EBIT."""
    plain = value_fcff(APPLE, ICR_2024)
    v = value_fcff(replace(APPLE, lease_liabilities=10_000), ICR_2024)
    interest = 10_000 * (APPLE.risk_free_rate + plain.computed["default_spread"])
    assert v.computed["lease_interest"] == pytest.approx(interest)
    assert v.computed["ebit_adjusted"] == pytest.approx(APPLE.ebit + interest)
    assert v.computed["icr"] == plain.computed["icr"]               # Zinsdeckung bleibt beim ausgewiesenen EBIT
    assert v.intrinsic_value > plain.intrinsic_value
    assert plain.computed["lease_interest"] == 0                    # ohne Leasing wie bisher


def test_lease_interest_also_raises_past_earnings_and_the_cycle_margin():
    """Die Vorjahre bekommen den Zinsanteil nach Steuern, die Zielmarge den heutigen Anteil am Umsatz."""
    past = [PastYear(f"Jahr {i}", 100.0, 30.0, 500.0, lease=50.0) for i in range(8)]
    x = replace(APPLE, past_years=past, cycle_margin=0.25, lease_liabilities=10_000)
    v = value_fcff(x, ICR_2024)
    rate = v.computed["lease_rate"]
    earnings = 100.0 + 50.0 * rate * (1 - v.computed["tax_rate"])          # WI-Apple: ohne gesetzlichen Satz
    assert v.computed["roc"] == pytest.approx(earnings / 500.0)
    assert v.computed["reinvestment_rate"] == pytest.approx(30.0 / earnings)
    assert v.computed["ebit_margin_stable"] == pytest.approx(0.25 + 10_000 * rate / APPLE.revenue)


def test_minority_interest_and_preferred_stock_are_deducted():
    """Minderheitsanteile und Vorzugsaktien gehören nicht den Stammaktionären (Damodaran)."""
    plain = value_fcff(APPLE, ICR_2024)
    v = value_fcff(replace(APPLE, minority_interest=3_000, preferred_stock=2_000), ICR_2024)
    assert v.bridge["equity_value"] == pytest.approx(plain.bridge["equity_value"] - 5_000)
    assert v.bridge["enterprise_value"] == pytest.approx(plain.bridge["enterprise_value"])
    assert v.intrinsic_value == pytest.approx(plain.intrinsic_value - 5_000 / APPLE.diluted_shares)


def test_lease_rate_comes_from_the_normal_ebit_in_a_loss_year():
    """Verlustjahr mit normalisierter Marge: Der Leasingzins kommt aus der Zinsdeckung mit dem normalen EBIT, nicht aus
    der schlechtesten Bonitätsstufe des Verlustjahres."""
    loss = replace(APPLE, ebit=-0.02 * APPLE.revenue, income_before_tax=-0.03 * APPLE.revenue, income_tax_expense=0.0,
                   past_years=years(*[(100.0, 30.0, 500.0)] * 8), cycle_margin=0.25, lease_liabilities=10_000,
                   interest_expense=3_000)
    v = value_fcff(loss, ICR_2024)
    assert v.computed["lease_rate"] < APPLE.risk_free_rate + v.computed["default_spread"]
    normal_icr = interest_coverage(0.25 * APPLE.revenue, 3_000, APPLE.interest_income)[0]
    assert v.computed["lease_rate"] == pytest.approx(APPLE.risk_free_rate + synthetic_rating(normal_icr, ICR_2024)[1])


# --------------------------------------------------------------------------- Modell 2.6.0


def test_growth_cap_lowers_reinvestment_with_the_flag_only():
    """Wird das Startwachstum auf 15 % gedeckelt, sinkt mit dem Schalter die Reinvestitionsquote auf Wachstum ÷ Rendite;
    ohne Schalter bleibt sie wie im WI-Rechenweg."""
    x = replace(APPLE, capex=60_000, equity_prev=20_000, debt_prev=0, cash_prev=0)
    old, new = value_fcff(x, ICR_2024), value_fcff(replace(x, cap_reinvestment=True), ICR_2024)
    assert old.computed["g_start"] == new.computed["g_start"] == 0.15
    assert new.computed["reinvestment_rate"] == pytest.approx(0.15 / new.computed["roc"])
    assert old.computed["reinvestment_rate"] == pytest.approx(old.computed["g_fundamental"] / old.computed["roc"])
    assert new.intrinsic_value > old.intrinsic_value
    assert any("Reinvestitionsquote" in n for n in new.notes) and not any("Reinvestitionsquote" in n for n in old.notes)


def test_growth_cap_reinvestment_is_not_touched_without_cap_or_with_historical_growth():
    """Greift der Deckel nicht, ändert der Schalter nichts."""
    assert (value_fcff(replace(APPLE, cap_reinvestment=True), ICR_2024).intrinsic_value
            == value_fcff(APPLE, ICR_2024).intrinsic_value)


def test_growth_cap_reinvestment_in_the_fcfe_path():
    x = replace(JPM, equity_prev=JPM.equity_prev * 0.25)
    old, new = value_fcfe(x), value_fcfe(replace(x, cap_reinvestment=True))
    assert new.computed["equity_reinvestment_rate"] == pytest.approx(0.15 / new.computed["roe"])
    assert old.computed["equity_reinvestment_rate"] > new.computed["equity_reinvestment_rate"]


def test_non_bank_financials_are_valued_like_industrials():
    """Zahlungsnetzwerke, Börsen, Datenanbieter, Makler: FCFF; Kreditgeber und Banken bleiben im FCFE-Pfad."""
    sector = "Financial Services"
    assert classify(sector, 0.1, 1, 1, "V", "Financial - Credit Services") == "Mature"
    assert classify(sector, 0.1, 1, 1, "SPGI", "Financial - Data & Stock Exchanges") == "Mature"
    assert classify(sector, 0.1, 1, 1, "AON", "Insurance - Brokers") == "Mature"
    assert classify(sector, 0.1, 1, 1, "COF", "Financial - Credit Services") == "Financial"
    assert classify(sector, 0.1, 1, 1, "JPM", "Banks - Diversified") == "Financial"
    assert classify(sector, 0.1, 1, 1) == "Financial"                      # wie im WI-Projekt: nur der Sektor zählt
    assert is_non_bank_financial("MA", None) and not is_non_bank_financial("AXP", "Financial - Credit Services")


def test_non_banks_form_their_own_peer_group():
    """Beta und Kapitalstruktur der Nicht-Banken kommen von ihresgleichen, nicht von den Banken."""
    assert peer_group("Financial Services", "V", "Financial - Credit Services") == NON_BANK_GROUP
    assert peer_group("Financial Services", "JPM", "Banks - Diversified") == "Financial Services"
    assert peer_group("Technology", "AAPL", "Consumer Electronics") == "Technology"
    assert peer_group(None, "AAPL", None) is None


# --------------------------------------------------------------------------- Modell 2.7.0


def test_dividend_group_by_industry_not_by_failure():
    assert dividend_group("Real Estate", "REIT - Retail") == REIT_GROUP
    assert dividend_group("Utilities", "Regulated Electric") == UTILITY_GROUP
    assert dividend_group("Utilities", "Diversified Utilities") == UTILITY_GROUP
    assert dividend_group("Utilities", "Independent Power Producers") is None     # unregulierte Stromerzeuger: FCFF
    assert dividend_group("Real Estate", "Real Estate - Services") is None
    assert dividend_group("Technology", "Software") is None


def test_dividend_companies_use_equity_path_with_own_peer_group():
    assert uses_equity_path("Utilities", "DUK", "Regulated Electric")
    assert uses_equity_path("Real Estate", "O", "REIT - Retail")
    assert uses_equity_path("Financial Services", "JPM", "Banks - Diversified")
    assert not uses_equity_path("Financial Services", "V", "Credit Services")
    assert not uses_equity_path("Technology", "AAPL", "Consumer Electronics")
    assert peer_group("Utilities", "DUK", "Regulated Electric") == UTILITY_GROUP
    assert peer_group("Real Estate", "O", "REIT - Retail") == REIT_GROUP
    assert peer_group("Utilities", "NRG", "Independent Power Producers") == "Utilities"
    assert classify("Utilities", 0.03, 1.0, 1.0, "DUK", "Regulated Electric") == "Dividend"


def test_dividend_type_is_reported_by_fcfe_valuation():
    x = replace(JPM, company_type="Dividend") if hasattr(JPM, "company_type") else None
    assert x is not None
    assert value_fcfe(x).company_type == "Dividend"
    assert value_fcfe(JPM).company_type == "Financial"


GROWTH = replace(APPLE, growth_model=True, revenue_cagr=0.25, target_margin=0.45, growth_sales_to_capital=1.5)


def test_growth_method_is_off_by_default_and_below_trigger():
    base = value_fcff(APPLE, ICR_2024)
    assert value_fcff(replace(GROWTH, growth_model=False), ICR_2024).intrinsic_value == base.intrinsic_value
    assert value_fcff(replace(GROWTH, revenue_cagr=0.10), ICR_2024).intrinsic_value == base.intrinsic_value
    assert value_fcff(replace(GROWTH, target_margin=None), ICR_2024).intrinsic_value == base.intrinsic_value
    assert not base.computed["growth_model"]


def test_growth_method_follows_the_revenue_path():
    v = value_fcff(GROWTH, ICR_2024)
    c = v.computed
    assert c["growth_model"] and v.company_type == "Growth"
    assert c["g_start"] == pytest.approx(0.25)
    growth = [p.growth for p in v.projection]
    assert growth[:5] == [pytest.approx(0.25)] * 5                       # volles Wachstum in den ersten Jahren
    assert growth[-1] == pytest.approx(c["g_stable"])                    # dann linear auf das Dauerwachstum
    assert all(a >= b for a, b in zip(growth, growth[1:]))
    # Reinvestition = Umsatzzuwachs ÷ Umsatz je Kapital
    first = v.projection[0]
    assert first.base == pytest.approx(GROWTH.revenue * 1.25)
    margin_1 = c["ebit_margin"] + (0.45 - c["ebit_margin"]) / 5
    earnings = first.base * (margin_1 * (1 - first.tax_rate) + c["rd_margin"])
    assert first.cash_flow == pytest.approx(earnings - GROWTH.revenue * 0.25 / 1.5)
    assert c["target_margin"] == pytest.approx(0.45)
    low = value_fcff(replace(GROWTH, target_margin=0.05), ICR_2024).computed   # nie unter der heutigen Marge
    assert low["target_margin"] == pytest.approx(low["ebit_margin"])


def test_growth_method_caps_start_growth():
    v = value_fcff(replace(GROWTH, revenue_cagr=0.80), ICR_2024)
    assert v.computed["g_start"] == pytest.approx(GROWTH_START_CAP)
    assert "begrenzt" in v.computed["g_source"]


def test_growth_method_values_a_loss_making_company():
    """Young Growth: Verlust im Basisjahr, die Marge steigt zur Zielmarge der Branche (kein Abbruch wie in der alten Methode)."""
    loss = replace(GROWTH, ebit=-0.05 * GROWTH.revenue, income_before_tax=-0.05 * GROWTH.revenue,
                   income_tax_expense=0.0, past_years=None, cycle_margin=None)
    with pytest.raises(ValuationError):
        value_fcff(replace(loss, growth_model=False), ICR_2024)
    v = value_fcff(loss, ICR_2024)
    assert v.company_type == "Young Growth"
    assert v.computed["growth_model"] and v.computed["ebit_margin"] < 0
    assert v.projection[-1].cash_flow > 0
    assert v.intrinsic_value > 0


def test_fcfe_loss_year_uses_average_of_previous_years_only_with_flag():
    loss = replace(JPM, net_income=-1e9, past_years=years((10e9, 4e9, 80e9), (12e9, 5e9, 80e9), (11e9, 4e9, 80e9)))
    with pytest.raises(ValuationError):
        value_fcfe(loss)
    v = value_fcfe(replace(loss, normalize_loss=True))
    assert v.intrinsic_value > 0 and any("Durchschnitt" in n for n in v.notes)
    with pytest.raises(ValuationError):                          # Vorjahre ebenfalls Verlust: weiter nicht bewertbar
        value_fcfe(replace(loss, normalize_loss=True, past_years=years((-1e9, 0, 80e9), (-2e9, 0, 80e9), (1e9, 0, 80e9))))
