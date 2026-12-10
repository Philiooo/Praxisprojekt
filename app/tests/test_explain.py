"""Tests der Tooltip-Erklärungen „Warum hat sich der Wert verändert?“ (domain/explain.py).

Zahlen an Apple angelehnt (Mrd. $). Geprüft wird vor allem, dass die Bausteine genau aufgehen und die
Richtung (grün/rot) stimmt.
"""

import re

from app.domain.explain import cash_tip, fcff_blocks, payout_tip, return_tip, solidity_tip

B = 1e9


def plain(html: str) -> str:
    return re.sub(r"<[^>]+>", "", html.replace("<br>", "\n"))


def year(label, revenue, ebit, taxes, capex, dep, delta_wc, **extra):
    row = {"label": label, "revenue": revenue * B, "ebit": ebit * B, "taxes": taxes * B, "capex": capex * B,
           "depreciation": dep * B, "delta_wc": delta_wc * B,
           "cash": (ebit - taxes - capex + dep - delta_wc) * B, "dividends": 14 * B, "buybacks": 66 * B,
           "payout": 80 * B, "cash_assets": 200 * B, "debt": 110 * B, "roc": None, "roc_earnings": None,
           "roc_capital": None, "capital": {}}
    row.update(extra)
    return row


Y2017 = year("2017", 229.2, 61.3, 15.1, 12.8, 10.2, 5.0)
Y2018 = year("2018", 265.6, 70.9, 13.0, 13.3, 10.9, -34.7)


def test_blocks_add_up_and_biggest_driver_comes_first():
    assert abs(sum(v for _, v in fcff_blocks(Y2017, Y2018)) - (Y2018["cash"] - Y2017["cash"]) / B) < 1e-9
    lines = plain(cash_tip(Y2017, Y2018, False, "Free Cashflow")).splitlines()
    assert lines[0] == "2018: Free Cashflow 90,2 Mrd. $ (+134 %)"
    assert lines[2].startswith("Working Capital +39,7 Mrd. $ (34,7 Mrd. $ freigesetzt, Vorjahr 5,0 Mrd. $ gebunden)")
    assert lines[3].startswith("EBIT +9,6 Mrd. $ (Umsatz +16 %")


def test_ttm_has_no_why():
    ttm = dict(Y2018, label="TTM 06/24")
    assert "Warum" not in plain(cash_tip(Y2018, ttm, False, "Free Cashflow"))


def test_return_tip_names_earnings_capital_and_buybacks():
    prev = dict(Y2017, label="2020", roc=0.334, roc_earnings=63.4 * B, roc_capital=189.9 * B, buybacks=71.5 * B,
                capital={"equity": 90.5 * B, "debt": 108 * B, "cash": 48.8 * B, "research": 40 * B})
    cur = dict(Y2018, label="2021", roc=0.52, roc_earnings=102.2 * B, roc_capital=196.5 * B,
               capital={"equity": 65.3 * B, "debt": 112 * B, "cash": 38 * B, "research": 57 * B})
    text = plain(return_tip(prev, cur, 0.098, False))
    assert "Abstand +42,2 %-Punkte" in text and "63,4 Mrd. $ → 102,2 Mrd. $ +61 %" in text
    assert "Eigenkapital 90,5 Mrd. $ → 65,3 Mrd. $ (Aktienrückkäufe 2020: 71,5 Mrd. $)" in text


def test_solidity_tip_adds_up():
    prev = dict(Y2017, cash_assets=237.1 * B, debt=114.5 * B)
    cur = dict(Y2018, cash_assets=205.9 * B, debt=108.0 * B, payout=80.2 * B)
    text = plain(solidity_tip(prev, cur))
    change = (205.9 - 108.0) - (237.1 - 114.5)
    rest = change - cur["cash"] / B + 80.2
    assert f"Übriges {'+' if rest >= 0 else '−'}{int(abs(rest) * 10) / 10:.1f}".replace(".", ",") + " Mrd. $" in text


def test_payout_gap_paid_from_cash():
    prev = dict(Y2017, cash_assets=237.1 * B, debt=114.5 * B)
    cur = year("2019", 260.2, 63.9, 10.2, 10.5, 12.5, 3.5, cash_assets=205.9 * B, debt=108.0 * B,
               dividends=14.1 * B, buybacks=66.1 * B, payout=80.2 * B)
    text = plain(payout_tip(prev, cur, False, "Free Cashflow"))
    assert "Lücke 28,0 Mrd. $" in text and "aus der Kasse" in text


def test_amounts_are_truncated_and_small_ones_in_millions():
    """Vorgabe des Betreuers: abschneiden statt runden, unter 1 Mrd. in Mio., immer mit Einheit."""
    from app.domain.explain import amount, bar_label
    assert amount(1.99) == "1,9 Mrd. $"
    assert amount(-0.87) == "−870 Mio. $"
    assert amount(0.9999) == "999 Mio. $"
    assert amount(39.7, sign=True) == "+39,7 Mrd. $"                   # binär 39,6999… – trotzdem 39,7
    assert bar_label(1.99) == "1,9" and bar_label(0.3) == "300 Mio."


def test_year_sentences_name_the_main_reason():
    """Aufklappbare Jahresübersicht: je Jahr ein Satz mit dem wichtigsten Grund."""
    from app.domain.explain import cash_story, payout_story, return_story
    assert "vor allem durch das Working Capital (+39,7 Mrd. $" in cash_story(Y2017, Y2018, False, "Free Cashflow")
    prev = dict(Y2017, label="2020", roc=0.334, roc_earnings=63.4 * B, roc_capital=189.9 * B)
    cur = dict(Y2018, label="2021", roc=0.52, roc_earnings=102.2 * B, roc_capital=196.5 * B)
    assert "vor allem durch den höheren Gewinn (+61 %)" in return_story(prev, cur, 0.098, False)
    nothing = dict(Y2018, payout=0.0, cash=-8.7 * B)
    assert "keine Ausschüttung" in payout_story(Y2017, nothing, False, "Free Cashflow")