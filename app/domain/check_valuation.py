"""Prüft die Bausteine der Bewertung an Beispielen aus dem WI-Projekt: python -m app.domain.check_valuation"""

import math

from app.domain.valuation import (FcfeInputs, FcffInputs, RatingClass, classify, interest_coverage,
                                  interpolate, investment_signal, synthetic_rating, value_fcfe, value_fcff)

# Auszug ICR-Tabelle 2024 (WI Tab. 3.1)
TABLE_2024 = [
    RatingClass(8.5, "AAA", 0.0059),
    RatingClass(6.5, "AA", 0.0070),
    RatingClass(5.5, "A+", 0.0092),
    RatingClass(float("-inf"), "D", 0.1900),
]


def check(name: str, actual, expected) -> None:
    if isinstance(actual, float) and isinstance(expected, float):
        same = math.isclose(actual, expected, rel_tol=1e-9)   # Kommazahlen nie mit == vergleichen
    else:
        same = actual == expected
    status = "ok" if same else "FALSCH"
    print(f"{status:<7} {name:<45} {actual!r}  (erwartet {expected!r})")


# --------------------------------------------------------------------------- 8b: FCFF Apple (WI Kap. 7)

ICR_2024 = [
    RatingClass(8.50, "AAA", 0.0059), RatingClass(6.50, "AA", 0.0070), RatingClass(5.50, "A+", 0.0092),
    RatingClass(4.25, "A", 0.0107), RatingClass(3.00, "A-", 0.0121), RatingClass(2.50, "BBB", 0.0147),
    RatingClass(2.25, "BB+", 0.0174), RatingClass(2.00, "BB", 0.0221), RatingClass(1.75, "B+", 0.0314),
    RatingClass(1.50, "B", 0.0361), RatingClass(1.25, "B-", 0.0524), RatingClass(0.80, "CCC", 0.0851),
    RatingClass(0.65, "CC", 0.1178), RatingClass(0.20, "C", 0.1700), RatingClass(float("-inf"), "D", 0.2000),
]

# Rohdaten aus WI Tab. 7.1, Beträge in Mio. USD, Aktien in Mio. Stück
APPLE = FcffInputs(
    ticker="AAPL", sector="Technology",
    revenue=391_035, revenue_prev=383_285, ebit=123_216, interest_expense=0, interest_income=None,
    income_tax_expense=29_749, income_before_tax=123_485,
    capex=9_447, depreciation_amortization=11_445, delta_working_capital=-3_651,
    equity_prev=62_146, debt_prev=123_930, cash_prev=29_965,
    debt=119_059, cash=29_943, short_term_investments=35_228, long_term_investments=91_479,
    market_cap=3_532_988.47, share_price=231.78, diluted_shares=15_242.85,
    beta=1.092, risk_free_rate=0.0402, equity_risk_premium=0.0433, debt_ratio_stable=0.0756,
)


def check_close(name: str, actual: float, expected: float, tolerance: float) -> None:
    """Vergleich mit Toleranz: Die Tabellen im WI-Projekt sind gerundet."""
    status = "ok" if abs(actual - expected) <= tolerance else "FALSCH"
    print(f"{status:<7} {name:<45} {actual:>16,.4f}  (WI {expected:,})")


def check_fcff_apple() -> None:
    v = value_fcff(APPLE, ICR_2024)
    c = v.computed
    print("\nApple – Kennzahlen (Tab. 7.2), Prozent auf 0,01 % gerundet")
    for key, expected in [("tax_rate", 0.2409), ("roc", 0.5991), ("reinvestment_rate", -0.0604),
                          ("g_start", 0.0202), ("cost_of_equity", 0.0875), ("cost_of_debt", 0.0350),
                          ("wacc", 0.0858), ("g_stable", 0.0202), ("wacc_stable", 0.0798)]:
        check_close(key, c[key], expected, 0.00006)
    print("\nApple – Beträge in Mio. USD")
    for key, expected in [("invested_capital", 156_111), ("after_tax_ebit", 93_531.81), ("fcff", 99_180.81)]:
        check_close(key, c[key], expected, 0.6)
    check_close("Umsatz Jahr 10 (Tab. 7.3)", v.projection[-1].base, 477_698, 1)
    check_close("Terminal Value (Tab. 7.4)", v.terminal["terminal_value"], 1_664_273.34, 170)
    print("\nApple – Ergebnis (Tab. 7.5), Toleranz 0,1 % wegen Rundung im WI-Projekt")
    check_close("Fairer Wert je Aktie", v.intrinsic_value, 92.71, 0.0928)
    print(f"\nTyp: {v.company_type}, Rating: {c['rating']}, Wachstum: {c['g_source']}")
    print(f"Kurs {v.market_price} $, Abweichung {v.difference_percent:.1%} -> {v.investment_signal}")
    for note in v.notes:
        print("Hinweis:", note)

# --------------------------------------------------------------------------- 8d: FCFE JPMorgan (WI Kap. 8)

# Rohdaten aus WI Tab. 8.1, Beträge in Mio. USD, Aktien in Mio. Stück
JPM = FcfeInputs(
    ticker="JPM", sector="Financial Services",
    net_income=53_773, net_income_prev=51_253, equity_prev=317_371,
    dividends_paid=14_351, net_share_repurchases=22_554,
    share_price=223.64, diluted_shares=2_865.90,
    beta=1.068, risk_free_rate=0.0402, equity_risk_premium=0.0433,
)


def check_fcfe_jpm() -> None:
    v = value_fcfe(JPM)
    c = v.computed
    print("\nJPMorgan – Kennzahlen (Tab. 8.2)")
    for key, expected in [("roe", 0.1694), ("equity_reinvestment_rate", 0.3137), ("g_start", 0.0531),
                          ("payout_ratio", 0.2669), ("cost_of_equity", 0.0864), ("g_stable", 0.0402),
                          ("roe_stable", 0.1335), ("equity_reinvestment_rate_stable", 0.3011)]:
        check_close(key, c[key], expected, 0.00006)
    check_close("FCFE Basisjahr", c["fcfe"], 36_905, 0.6)
    check_close("Jahresüberschuss Jahr 10 (Tab. 8.3)", v.projection[-1].base, 84_327, 1.5)
    check_close("Terminal Value (Tab. 8.4)", v.terminal["terminal_value"], 1_415_779, 2)
    print("\nJPMorgan – Ergebnis (Tab. 8.5), Toleranz 0,1 %")
    check_close("Fairer Wert je Aktie", v.intrinsic_value, 323.08, 0.324)
    print(f"\nTyp: {v.company_type}, Pfad: {v.path}, Wachstum: {c['g_source']}")
    print(f"Kurs {v.market_price} $, Abweichung {v.difference_percent:+.1%} -> {v.investment_signal}")


if __name__ == "__main__":
    # Apple weist keinen Zinsaufwand aus -> Fallback auf AAA (WI Kap. 7.2)
    icr, _ = interest_coverage(ebit=123_216, interest_expense=0, interest_income=0)
    check("Apple: ICR", icr, None)
    check("Apple: Rating", synthetic_rating(icr, TABLE_2024)[:2], ("AAA", 0.0059))
    check("ICR 7,0 -> AA", synthetic_rating(7.0, TABLE_2024)[:2], ("AA", 0.0070))
    check("ICR negativ -> D", synthetic_rating(-3.0, TABLE_2024)[0], "D")

    check("Apple: Typ (Wachstum 2,0 %, EBIT > 0, FCFF > 0)", classify("Technology", 0.0202, 1, 1), "Mature")
    check("JPMorgan: Typ", classify("Financial Services", 0.10, 1, 1), "Financial")
    check("Wachstum 25 %, EBIT < 0", classify("Technology", 0.25, -1, -1), "Young Growth")
    check("Umsatz schrumpft", classify("Energy", -0.05, 1, 1), "Declining")

    check("Interpolation Jahr 0", interpolate(0.10, 0.04, 0), 0.10)
    check("Interpolation Jahr 5", interpolate(0.10, 0.04, 5), 0.07)
    check("Interpolation Jahr 10", interpolate(0.10, 0.04, 10), 0.04)

    check("Signal: Kurs 231,78, Wert 92,71", investment_signal(92.71 / 231.78 - 1),
          "Nicht kaufen – deutlich überbewertet")
    
    check_fcff_apple()

    check_fcfe_jpm()