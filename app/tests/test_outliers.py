"""Tests der Ausreißer-Kästen (domain/outliers.py) mit kleinen, von Hand gebauten Geschäftsjahren.

Die Zahlen sind an Apple angelehnt (2017–2019, Mrd. $), damit man das Ergebnis mit der Seite vergleichen kann.
"""

from app.domain.outliers import (cash_notes, fcff_blocks, is_jump, number_notes, payout_notes, relative,
                                 return_notes, solidity_notes)

B = 1e9


def year(label, revenue, ebit, taxes, capex, dep, delta_wc, **extra):
    cash = ebit - taxes - capex + dep - delta_wc
    row = {"label": label, "revenue": revenue * B, "ebit": ebit * B, "taxes": taxes * B, "capex": capex * B,
           "depreciation": dep * B, "delta_wc": delta_wc * B, "cash": cash * B, "net_income": cash * B,
           "dividends": 0.0, "buybacks": 0.0, "payout": 0.0, "cash_assets": 100 * B, "debt": 50 * B,
           "roc": None, "roe": None, "roc_earnings": None, "roc_capital": None, "capital": {}, "equity_prev": None}
    row.update({k: v * B if isinstance(v, (int, float)) and k not in ("roc", "roe") else v for k, v in extra.items()})
    return row


YEARS = [year("2016", 216, 60, 15, 13, 10, 0),
         year("2017", 229, 61, 15, 12.5, 10, 5.0),        # Working Capital bindet 5
         year("2018", 266, 71, 13, 13, 11, -34.7),        # setzt 34,7 frei -> FCFF springt
         year("2019", 260, 64, 10, 10.5, 12, 3.5),        # wieder gebunden -> FCFF fällt zurück
         year("TTM 06/24", 386, 120, 18, 9, 11, 0)]


def test_blocks_add_up_to_the_change():
    """Die Beiträge der Bausteine ergeben zusammen genau die Veränderung des FCFF."""
    prev, cur = YEARS[1], YEARS[2]
    assert abs(sum(c for _, c in fcff_blocks(prev, cur)) - (cur["cash"] - prev["cash"])) < 1


def test_jump_rules():
    assert is_jump(40 * B, 90 * B, 266 * B)                     # +125 %
    assert not is_jump(40 * B, 45 * B, 266 * B)                 # +12 %: kein Ausreißer
    assert not is_jump(1 * B, 2 * B, 266 * B)                   # +100 %, aber unter 2 % des Umsatzes
    assert is_jump(10 * B, -10 * B, 100 * B)                    # Vorzeichenwechsel zählt über den Betrag
    assert relative(10 * B, -10 * B) is None                    # keine irreführende Prozentzahl (−200 %)


def test_cash_note_names_driver_and_reversal():
    notes = cash_notes(YEARS, False, "Free Cashflow")
    assert [n.label for n in notes] == ["2018"]                 # 2019 gehört als Gegenbewegung in denselben Kasten
    note = notes[0]
    assert "2019 wieder" in note.title
    assert "**Working Capital** (+39,7 Mrd. $)" in note.text
    assert "Einmaleffekt" in note.text
    assert note.short == "Größter Treiber: Working Capital (+39,7 Mrd. $), 2019 umgekehrt – ein Einmaleffekt."


def test_ttm_is_not_checked():
    """Die TTM-Säule überlappt mit dem letzten Geschäftsjahr und bekommt keinen Kasten."""
    assert all(not n.label.startswith("TTM") for n in cash_notes(YEARS, False, "Free Cashflow"))


def test_return_note_splits_earnings_and_capital():
    years = [year("2020", 275, 66, 10, 7, 11, 0, roc=0.33, roc_earnings=63.4, roc_capital=189.9,
                  capital={"equity": 90.5 * B, "debt": 108 * B, "cash": 48.8 * B, "research": 40 * B},
                  buybacks=60.0),
             year("2021", 366, 109, 15, 11, 11, 0, roc=0.52, roc_earnings=102.2, roc_capital=196.5,
                  capital={"equity": 65.3 * B, "debt": 112 * B, "cash": 38 * B, "research": 57 * B},
                  buybacks=71.5)]
    years[0]["buybacks"] = 71.5 * B
    note = return_notes(years, False)[0]
    assert note.title == "2021: Kapitalrendite von 33 % auf 52 %."
    assert "größeren Anteil hatte der **Gewinn**" in note.text
    assert note.short == "Vor allem durch den höheren Gewinn (+61 %)."
    assert "Eigenkapital 90,5 Mrd. $ → 65,3 Mrd. $" in note.text
    assert "71,5 Mrd. $ in Aktienrückkäufe" in note.text


def test_payout_gap_and_source():
    years = [year("2018", 266, 71, 13, 13, 11, 0, cash_assets=237.1, debt=114.5),
             year("2019", 260, 64, 10, 10.5, 12, 3.5, cash_assets=205.9, debt=108.0, dividends=14.1,
                  buybacks=66.1, payout=80.2)]
    note = payout_notes(years, False, "Free Cashflow")[0]
    assert "Lücke" in note.title and "**aus der Kasse**" in note.text


def test_solidity_and_numbering():
    years = [year("2016", 216, 60, 15, 13, 10, 0, debt=87.0), year("2017", 229, 61, 15, 12.5, 10, 5, debt=115.7)]
    groups = [solidity_notes(years), payout_notes(years, False, "Free Cashflow")]
    number_notes(groups)
    assert groups[0][0].number == "①" and "Schulden +28,7 Mrd. $" in groups[0][0].title