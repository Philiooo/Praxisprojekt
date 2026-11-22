"""Tests des systematischen Rückblicks (domain/evaluation.py): Ränge, Rangkorrelation, Quintile, Auswertung."""

import pytest

from app.domain.evaluation import quintile_of, ranks, signal_of, spearman, summarize


def test_ranks_give_ties_the_mean_rank():
    assert ranks([10.0, 30.0, 20.0]) == [1.0, 3.0, 2.0]
    assert ranks([5.0, 5.0, 1.0]) == [2.5, 2.5, 1.0]


def test_spearman_measures_the_order_not_the_size():
    assert spearman([1, 2, 3, 4], [10, 20, 30, 1000]) == pytest.approx(1.0)     # gleiche Reihenfolge
    assert spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)          # umgekehrte Reihenfolge
    assert spearman([1, 2], [1, 2]) is None                                     # zu wenige Werte


def test_quintiles_split_one_year_into_five_equal_groups():
    points = [{"difference": d} for d in (0.5, -0.5, 0.1, 0.3, -0.1, 0.0, 0.2, -0.3, 0.4, -0.2)]
    q = quintile_of(points)
    assert q[0] == 1 and q[8] == 1                    # +50 % und +40 %: am günstigsten
    assert q[1] == 5 and q[7] == 5                    # −50 % und −30 %: am teuersten
    assert sorted(q) == [1, 1, 2, 2, 3, 3, 4, 4, 5, 5]


def test_summary_per_year_and_signal():
    """Ein Jahr, in dem die günstigsten Aktien am besten liefen: Korrelation +1, Q1 schlägt den Markt."""
    points = [{"year": 2020, "ticker": f"T{i}", "path": "FCFF", "difference": d, "excess": d / 2}
              for i, d in enumerate((0.6, 0.3, 0.1, -0.1, -0.4))]
    s = summarize(points)
    assert s["correlation_by_year"][2020] == pytest.approx(1.0)
    assert s["quintiles"][1]["mean"] == pytest.approx(0.3)
    assert s["quintiles"][5]["hit_rate"] == 0
    assert s["signals"]["Kaufen"]["n"] == 2 and signal_of(-0.4) == "Nicht kaufen"