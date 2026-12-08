"""Tests der Diagramm-Hilfen: Beschriftung „Veränderung zum Vorjahr“ (Grafik 2) und grün/rote Fläche (Grafik 3).

Immer Prozent, bezogen auf den Betrag des Vorjahres, damit „+“ auch bei negativen Werten immer besser heißt.
Zahlen von Boeing und Apple (Mrd. $).
"""

from app.views.charts import year_change

B = 1e9


def test_percent_when_both_years_positive():
    assert year_change(39 * B, 90 * B) == "+131 %"
    assert year_change(90 * B, 52 * B) == "−42 %"


def test_large_jumps_are_capped_both_ways():
    assert year_change(0.5 * B, 5 * B) == "> +200 %"
    assert year_change(-6 * B, -29 * B) == "< −200 %"            # Verlust fast fünfmal so groß: schlechter


def test_sign_change_keeps_the_right_direction():
    assert year_change(13 * B, -6 * B) == "−146 %"               # ins Minus: schlechter
    assert year_change(-9 * B, 1 * B) == "+111 %"                # ins Plus: besser


def test_two_losses_divide_by_the_amount_of_the_previous_year():
    assert year_change(-29 * B, -9 * B) == "+69 %"               # Verlust kleiner: besser
    assert year_change(-20 * B, -30 * B) == "−50 %"              # Verlust größer: schlechter


def test_missing_or_zero_previous_year_gives_no_label():
    assert year_change(None, 5 * B) == ""
    assert year_change(0, 5 * B) == ""


def test_spread_areas_switch_colour_at_the_crossing():
    """Grafik 3: Kreuzt die Rendite die Kapitalkosten zwischen zwei Jahren, wechselt die Farbe am Schnittpunkt."""
    from app.views.charts import spread_areas
    areas = spread_areas([45.0, -10.0], [8.5, 8.5])                  # Boeing 2018 -> 2019
    assert [above for _, _, above in areas] == [True, False]
    (x_green, y_green, _), (x_red, _, _) = areas
    assert x_green[1] == x_red[0] and 0 < x_green[1] < 1             # Schnittpunkt zwischen den Jahren
    assert y_green[1] == 8.5                                          # … genau auf der Linie der Kapitalkosten