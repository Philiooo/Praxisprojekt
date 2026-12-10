"""Zyklische Unternehmen erkennen und ihre Marge über einen ganzen Zyklus normalisieren (Modell 2.5).

Damodaran (Investment Valuation, Kap. zu zyklischen Unternehmen): Bei zyklischen Unternehmen spiegelt das letzte Jahr
einen Boom oder eine Krise. Bewertet wird deshalb mit einer „normalen“ Marge über einen ganzen Zyklus, nicht mit der
heutigen.

Umsetzung, rein regelbasiert und aus den eigenen Daten berechnet:
1. Erkennen über das Umsatz-Beta: Wie stark bewegt sich der Umsatz mit der Konjunktur? Die Konjunktur ist je Jahr das
   mittlere Umsatzwachstum (Median) aller S&P-500-Mitglieder am Stichtag. Das Umsatz-Beta ist die Steigung der
   Regression des eigenen Umsatzwachstums auf dieses Konjunkturwachstum über bis zu 10 Jahre, dazu die Korrelation.
   Zyklisch: Umsatz-Beta >= 2,5 und Korrelation >= 0,5 – der Umsatz schwankt mindestens 2,5-mal so stark wie die
   Wirtschaft und folgt ihr erkennbar. Eine einfachere Regel (Marge schwankt stark) wurde geprüft und verworfen: Sie
   erfasst auch Wachstumsunternehmen mit steigender Marge (Amazon, Salesforce, Netflix), deren Umsatz unabhängig von
   der Konjunktur wächst; ihr Umsatz-Beta liegt nahe 0.
2. Normalisieren: Die Zielmarge ist der Median der operativen Marge (EBIT ÷ Umsatz) dieser Jahre. Der Median statt des
   Durchschnitts, damit einzelne Sonderjahre (z. B. Abschreibungen auf Ölfelder nach dem Preisverfall 2015) den Wert
   nicht verzerren.
3. Übergang: Die Marge läuft in 3 Jahren linear von der heutigen auf die Zielmarge, danach gilt die Zielmarge – auch
   im Terminal Value. Ein Boom endet nicht über Nacht.
4. Vorübergehender Verlust: Dieselbe Normalisierung gilt, wenn die heutige Marge negativ, der Median aber positiv ist
   (temporary_loss) – auch bei nicht zyklischen Unternehmen.
"""

from dataclasses import dataclass
from statistics import median

CYCLE_YEARS = 10               # so viele Jahre umfassen einen ganzen Zyklus (Damodaran: 7 bis 10)
MIN_CYCLE_YEARS = 7            # mit weniger Jahren kein ganzer Zyklus -> keine Normalisierung
CYCLE_TRANSITION_YEARS = 3     # in so vielen Jahren läuft die Marge auf die Zielmarge

CYCLICAL_REVENUE_BETA = 2.5    # Umsatz schwankt mindestens 2,5-mal so stark wie die Konjunktur
MIN_CORRELATION = 0.5          # und folgt ihr erkennbar


@dataclass(frozen=True)
class Sensitivity:
    """Umsatz-Beta (Steigung) und Korrelation des Umsatzwachstums gegenüber der Konjunktur."""
    beta: float
    correlation: float
    years: int


def revenue_sensitivity(company: list[float], market: list[float]) -> Sensitivity | None:
    """Regression des Umsatzwachstums des Unternehmens auf das Konjunkturwachstum, gleiche Jahre, neuestes zuerst.
    None bei weniger als 7 gemeinsamen Jahren oder wenn eine der Reihen nicht schwankt."""
    n = min(len(company), len(market), CYCLE_YEARS)
    if n < MIN_CYCLE_YEARS:
        return None
    xs, ys = market[:n], company[:n]
    mx, my = sum(xs) / n, sum(ys) / n
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    var_x, var_y = sum((x - mx) ** 2 for x in xs), sum((y - my) ** 2 for y in ys)
    if var_x == 0 or var_y == 0:
        return None
    return Sensitivity(cov / var_x, cov / (var_x * var_y) ** 0.5, n)


@dataclass(frozen=True)
class Cycle:
    """Operative Marge der letzten Jahre (neueste zuerst), ihr Median, die typische Abweichung (MAD) und die
    Empfindlichkeit des Umsatzes gegenüber der Konjunktur."""
    margins: list[float]
    median_margin: float
    spread: float
    sensitivity: Sensitivity | None
    cyclical: bool


def assess_cycle(margins: list[float], sensitivity: Sensitivity | None) -> Cycle | None:
    """Zyklisch, wenn Umsatz-Beta >= 2,5, Korrelation >= 0,5 und der Median der Marge positiv ist (ein Unternehmen,
    das im Mittel Verlust macht, ist kein Zyklusfall). None bei weniger als 7 Jahren Marge."""
    margins = margins[:CYCLE_YEARS]
    if len(margins) < MIN_CYCLE_YEARS:
        return None
    mid = median(margins)
    spread = median(abs(m - mid) for m in margins)
    cyclical = (sensitivity is not None and sensitivity.beta >= CYCLICAL_REVENUE_BETA
                and sensitivity.correlation >= MIN_CORRELATION and mid > 0)
    return Cycle(margins, mid, spread, sensitivity, cyclical)


def temporary_loss(cycle: Cycle, current_margin: float) -> bool:
    """Vorübergehender Verlust (Damodaran: normalisieren statt abbrechen): Die heutige operative Marge ist negativ, im
    Median der letzten Jahre aber positiv – etwa Intel 2024 mit Umbau und Sonderabschreibungen. Dann gilt wie bei
    zyklischen Unternehmen die Zielmarge über den Zyklus, sonst ergäbe sich aus einem Verlustjahr ein negativer Wert."""
    return current_margin <= 0 < cycle.median_margin


def margin_path(current: float, target: float | None, year: int) -> float:
    """Marge im Projektionsjahr: ohne Zielmarge die heutige (WI 5.1.3), sonst linear in CYCLE_TRANSITION_YEARS
    Jahren auf die Zielmarge."""
    if target is None:
        return current
    return current + (target - current) * min(year, CYCLE_TRANSITION_YEARS) / CYCLE_TRANSITION_YEARS