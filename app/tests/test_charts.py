"""Tests der Beschriftung „Veränderung zum Vorjahr“ in Grafik 2 (views/charts.py, year_change).

Prozent nur, wenn beide Jahre positiv sind; sonst Worte oder der Betrag, damit „+“ immer besser heißt.
Zahlen von Boeing und Apple (Mrd. $).
"""

from app.views.charts import year_change

B = 1e9


def test_percent_when_both_years_positive():
    assert year_change(39 * B, 90 * B) == "+131 %"
    assert year_change(90 * B, 52 * B) == "−42 %"


def test_large_jumps_are_capped():
    assert year_change(0.5 * B, 5 * B) == "> +200 %"


def test_sign_change_in_words():
    assert year_change(13 * B, -6 * B) == "ins Minus"
    assert year_change(-9 * B, 1 * B) == "ins Plus"


def test_two_losses_show_the_amount_with_the_right_direction():
    assert year_change(-6 * B, -29 * B) == "−23 Mrd. $"          # Verlust größer: schlechter
    assert year_change(-29 * B, -9 * B) == "+20 Mrd. $"          # Verlust kleiner: besser


def test_missing_value_gives_no_label():
    assert year_change(None, 5 * B) == ""