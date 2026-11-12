"""Investment-Check: sechs Kriterien mit Ampel (grün / gelb / rot) und ein Gesamturteil.

Reine Rechenlogik ohne Datenbank und ohne Streamlit – dadurch testbar. Die Grenzen sind Annahmen dieser Arbeit
und hier an einer Stelle gesammelt, damit sie sich begründen und ändern lassen:

- Bewertung:        Abweichung ≥ +20 % grün, < −20 % rot (WI-Projekt, Tab. 6.3).
- Wachstum:         Umsatz wächst mindestens 2 %-Punkte schneller als das Dauerwachstum des Modells und der
                    Free Cashflow mindestens so schnell wie das Dauerwachstum -> grün; schrumpfender Umsatz -> rot.
- Profitabilität:   Kapitalrendite mindestens 2 %-Punkte über den Kapitalkosten -> grün, darunter -> rot
                    (Damodaran: Wachstum schafft nur Wert, wenn die Rendite über den Kapitalkosten liegt).
- Stabilität:       synthetisches Rating A- oder besser -> grün, schlechter als BBB -> rot (Damodaran ICR-Tabelle).
- Ausschüttung:     Ausschüttung der letzten 5 Jahre aus dem Free Cashflow gedeckt -> grün,
                    mehr als 25 % darüber oder Free Cashflow negativ -> rot.
- Branche:          in mindestens 60 % der Kennzahlen besser als der Median -> grün, unter 40 % -> rot.
"""

from dataclasses import dataclass

GREEN, YELLOW, RED, GREY = "green", "yellow", "red", "grey"

SIGNAL_LIMIT = 0.20          # Bewertung: wie WI Tab. 6.3
GROWTH_MARGIN = 0.02         # Wachstum: Abstand zum Dauerwachstum
RETURN_MARGIN = 0.02         # Profitabilität: Abstand zu den Kapitalkosten
PAYOUT_TOLERANCE = 1.25      # Ausschüttung: bis 125 % des Free Cashflows noch gelb
RATING_ORDER = ["AAA", "AA", "A+", "A", "A-", "BBB", "BB+", "BB", "B+", "B", "B-", "CCC", "CC", "C", "D"]


@dataclass(frozen=True)
class Check:
    name: str
    light: str          # GREEN, YELLOW, RED oder GREY (nicht anwendbar)
    headline: str       # Kernzahl, z. B. "Kapitalrendite 72 %"
    detail: str         # kurze Einordnung


def cagr(first: float, last: float, years: int) -> float | None:
    """Durchschnittliches jährliches Wachstum. None, wenn ein Wert nicht positiv ist (dann nicht definiert)."""
    if first is None or last is None or first <= 0 or last <= 0 or years <= 0:
        return None
    return (last / first) ** (1 / years) - 1


def rate_valuation(deviation: float) -> str:
    if deviation >= SIGNAL_LIMIT:
        return GREEN
    return RED if deviation < -SIGNAL_LIMIT else YELLOW


def rate_growth(revenue_cagr: float | None, cash_cagr: float | None, g_stable: float) -> str:
    if revenue_cagr is None:
        return GREY
    if revenue_cagr < 0:
        return RED
    if revenue_cagr >= g_stable + GROWTH_MARGIN and cash_cagr is not None and cash_cagr >= g_stable:
        return GREEN
    return YELLOW


def rate_profitability(return_rate: float | None, cost_of_capital: float) -> str:
    if return_rate is None:
        return GREY
    if return_rate < cost_of_capital:
        return RED
    return GREEN if return_rate >= cost_of_capital + RETURN_MARGIN else YELLOW


def rate_stability(rating: str | None) -> str:
    grade = (rating or "").split("/")[-1].strip()      # ältere Tabellen schreiben z. B. "Aaa/AAA"
    if grade not in RATING_ORDER:
        return GREY
    position = RATING_ORDER.index(grade)
    if position <= RATING_ORDER.index("A-"):
        return GREEN
    return YELLOW if position <= RATING_ORDER.index("BBB") else RED


def rate_payout(payout_sum: float, cash_sum: float) -> str:
    if cash_sum <= 0:
        return RED
    if payout_sum <= cash_sum:
        return GREEN
    return YELLOW if payout_sum <= cash_sum * PAYOUT_TOLERANCE else RED


def rate_peers(better: int, total: int) -> str:
    if total == 0:
        return GREY
    share = better / total
    return GREEN if share >= 0.6 else (YELLOW if share >= 0.4 else RED)


def verdict(checks: list[Check]) -> str:
    """Gesamturteil: Preis (Bewertung) und Qualität (die übrigen Kriterien) getrennt betrachten –
    ein gutes Unternehmen ist nicht automatisch ein gutes Investment."""
    price = checks[0].light
    quality = [c.light for c in checks[1:] if c.light != GREY]
    strong = quality.count(GREEN) >= len(quality) / 2 and RED not in quality
    if price == GREEN:
        return ("Attraktiv: gutes Unternehmen zu einem günstigen Preis." if strong else
                "Günstig bewertet – aber das Unternehmen zeigt Schwächen.")
    if price == YELLOW:
        return ("Gutes Unternehmen zu einem fairen Preis – ohne Sicherheitsabstand." if strong else
                "Fair bewertet, mit Schwächen – eher abwarten.")
    return ("Ausgezeichnetes Unternehmen – aber zum aktuellen Kurs zu teuer." if strong else
            "Zu teuer und mit Schwächen – kein Kauf.")