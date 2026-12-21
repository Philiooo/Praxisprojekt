"""Erklärungen für die Tooltips der Grafiken 2 bis 5 im Investment-Check: Warum hat sich ein Wert verändert?

Reine Rechenlogik ohne Datenbank und ohne Streamlit – dadurch testbar. Die Texte sind kleines HTML (<b>, <br>,
<span>), wie es Plotly im Tooltip darstellt. Belegt wird das Warum mit Zahlen in zwei Stufen:

1. Welcher Baustein hat den Wert bewegt? FCFF = EBIT − Steuern − Investitionen + Abschreibungen − Zunahme
   Working Capital (3.6, Tab. 5.2); Kapitalrendite = Gewinn ÷ Kapital; Kasse − Schulden ändert sich um
   Cashflow − Ausschüttung + Übriges.
2. Eine Ebene tiefer: EBIT = Umsatz × Marge (Anteil von Umsatz und Marge an der Veränderung).

Was die Zahlen nicht liefern, sind die Ursachen dahinter (z. B. ein neues Produkt, eine Steuerreform); die stehen
im Text der Geschäftsberichte. Die Beiträge der Bausteine ergeben zusammen immer genau die Veränderung.
"""

import math

GREEN, RED, GREY = "#97C459", "#F09595", "#8FA8C8"
B = 1e9


# --------------------------------------------------------------------------- Formatierung


def num(x: float, digits: int = 1) -> str:
    """Deutsches Zahlenformat mit echtem Minuszeichen: -1234.5 -> '−1.234,5'."""
    text = f"{abs(x):,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"−{text}" if x < 0 and round(abs(x), digits) else text


def signed(x: float, digits: int = 1) -> str:
    return f"{'+' if x >= 0 else '−'}{num(abs(x), digits)}"


def truncate(x: float, digits: int) -> float:
    """Abschneiden statt runden (Vorgabe des Betreuers): 1,99 -> 1,9; −0,87 -> −0,8."""
    factor = 10 ** digits
    return math.trunc(round(x * factor, 6)) / factor   # round(…, 6): 39,7 ist binär 39,6999…, sonst würde 39,6


def amount(x: float, sign: bool = False) -> str:
    """Betrag in Mrd. $ als Text mit Einheit, abgeschnitten: ab 1 Mrd. in Mrd. $ mit einer Nachkommastelle
    (1,99 -> „1,9 Mrd. $“), darunter in Mio. $ ohne Nachkommastelle (0,999 -> „999 Mio. $“)."""
    if abs(x) >= 1:
        value, unit, digits = truncate(x, 1), "Mrd. $", 1
    else:
        value, unit, digits = truncate(x * 1000, 0), "Mio. $", 0
    return f"{signed(value, digits) if sign else num(value, digits)} {unit}"


def bar_label(x: float) -> str:
    """Zahl über einer Säule (Achse in Mrd. $): ab 1 Mrd. ohne Einheit, darunter mit „Mio.“; abgeschnitten."""
    return num(truncate(x, 1), 1) if abs(x) >= 1 else f"{num(truncate(x * 1000, 0), 0)} Mio."


def coloured_amount(x: float) -> str:
    """Betrag mit Vorzeichen und Einheit, grün (erhöht) oder rot (senkt)."""
    return f"<span style='color:{GREEN if x >= 0 else RED}'><b>{amount(x, sign=True)}</b></span>"


def coloured(x: float, digits: int = 1, suffix: str = "") -> str:
    """Beitrag grün (erhöht) oder rot (senkt)."""
    return f"<span style='color:{GREEN if x >= 0 else RED}'><b>{signed(x, digits)}{suffix}</b></span>"


def grey(text: str) -> str:
    return f"<span style='color:{GREY}'>{text}</span>"


def year_change(prev: float | None, cur: float | None, cap: float = 2.0) -> str:
    """Veränderung zum Vorjahr als Text, damit man sie ohne Nachdenken richtig liest:
    - beide Jahre positiv: Prozent wie üblich (90 → 52: „−42 %“);
    - beide Jahre negativ: Prozent auf die Höhe des Verlusts bezogen (−1 → −3: „+200 %“, der Verlust ist
      gewachsen; −29 → −9: „−69 %“, der Verlust ist geschrumpft) – die rote Säule zeigt, dass es ein Verlust ist;
    - Wechsel über die Null: „ins Minus“ bzw. „ins Plus“, denn dafür gibt es keine anschauliche Prozentzahl.
    Über +200 % wird gekappt, damit ein sehr kleines Vorjahr keine riesige Zahl erzeugt."""
    if prev is None or cur is None or prev == 0:
        return ""

    def percent(change: float) -> str:
        return f"> +{num(cap * 100, 0)} %" if change > cap else f"{signed(change * 100, 0)} %"

    if prev > 0 and cur > 0:
        return percent(cur / prev - 1)
    if prev < 0 and cur < 0:
        return percent(cur / prev - 1)                               # Verlust 1 → 3: +200 %
    return "ins Minus" if prev > 0 else "ins Plus" if cur > 0 else ""


def ttm(y: dict) -> bool:
    return y["label"].startswith("TTM")


# --------------------------------------------------------------------------- Grafik 2


def revenue_tip(prev: dict | None, cur: dict) -> str:
    head = f"<b>{cur['label']}: Umsatz {amount(cur['revenue'] / B)}</b>"
    if prev is None or ttm(cur):
        return head + ("<br>" + grey("letzte vier Quartale") if ttm(cur) else "")
    return head + f" ({year_change(prev['revenue'], cur['revenue'])})<br>" + grey(
        f"Vorjahr: {amount(prev['revenue'] / B)}")


def fcff_blocks(prev: dict, cur: dict) -> list[tuple[str, float]]:
    """Beitrag jedes Bausteins zur Veränderung des FCFF (Mrd. $); zusammen genau die Veränderung."""
    return [("EBIT", (cur["ebit"] - prev["ebit"]) / B),
            ("Steuern", -(cur["taxes"] - prev["taxes"]) / B),
            ("Investitionen", -(cur["capex"] - prev["capex"]) / B),
            ("Abschreibungen", (cur["depreciation"] - prev["depreciation"]) / B),
            ("Working Capital", -(cur["delta_wc"] - prev["delta_wc"]) / B)]


def has_blocks(y: dict) -> bool:
    return all(y.get(k) is not None for k in ("ebit", "taxes", "capex", "depreciation", "delta_wc", "cash"))


def revenue_and_margin(prev: dict, cur: dict, key: str) -> tuple[float, float, float, float]:
    """Gewinngröße = Umsatz × Marge: Beitrag des Umsatzes (ΔUmsatz × alte Marge) und der Marge (Umsatz × ΔMarge)."""
    m0, m1 = prev[key] / prev["revenue"], cur[key] / cur["revenue"]
    return (cur["revenue"] - prev["revenue"]) * m0 / B, cur["revenue"] * (m1 - m0) / B, m0, m1


def detail(name: str, prev: dict, cur: dict) -> str:
    """Eine Ebene tiefer, je Baustein."""
    if name == "EBIT" and prev["revenue"] and cur["revenue"]:
        _, _, m0, m1 = revenue_and_margin(prev, cur, "ebit")
        return grey(f" (Umsatz {year_change(prev['revenue'], cur['revenue'])}, "
                    f"Marge {num(m0 * 100)} → {num(m1 * 100)} %)")
    if name == "Working Capital":
        def state(wc):
            return f"{amount(abs(wc) / B)} {'gebunden' if wc >= 0 else 'freigesetzt'}"
        return grey(f" ({state(cur['delta_wc'])}, Vorjahr {state(prev['delta_wc'])})")
    return ""


def cash_tip(prev: dict | None, cur: dict, financial: bool, cash_name: str) -> str:
    """Tooltip der Cashflow-Säule: Betrag, Veränderung und warum – Bausteine nach Größe sortiert."""
    if cur["cash"] is None:
        return f"<b>{cur['label']}: {cash_name} nicht bestimmbar</b>"
    head = f"<b>{cur['label']}: {cash_name} {amount(cur['cash'] / B)}</b>"
    share = (f"<br>{grey('Anteil am Umsatz' if not financial else 'Nettomarge')}: "
             f"{num(cur['cash'] / cur['revenue'] * 100, 0)} %" if cur["revenue"] else "")
    if ttm(cur):
        return head + share + "<br>" + grey("letzte vier Quartale – überlappt mit dem letzten Geschäftsjahr")
    if prev is None or prev["cash"] is None:
        return head + share
    change = (cur["cash"] - prev["cash"]) / B
    label = year_change(prev["cash"], cur["cash"])
    lines = [head + ("" if label.endswith("$") else f" ({label})"),          # Betrag steht ohnehin darunter
             grey(f"Warum? Veränderung zum Vorjahr: {amount(change, sign=True)}")]
    if financial:
        from_revenue, from_margin, m0, m1 = revenue_and_margin(prev, cur, "cash")
        lines += [f"Umsatz {coloured_amount(from_revenue)}" + grey(f" ({year_change(prev['revenue'], cur['revenue'])})"),
                  f"Nettomarge {coloured_amount(from_margin)}" + grey(f" ({num(m0 * 100)} → {num(m1 * 100)} %)")]
    elif has_blocks(prev) and has_blocks(cur):
        for name, value in sorted(fcff_blocks(prev, cur), key=lambda b: -abs(b[1])):
            if abs(value) >= 0.0005:                     # unter 0,5 Mio. $ wäre „±0 Mio. $“ – weglassen
                lines.append(f"{name} {coloured_amount(value)}{detail(name, prev, cur)}")
    return "<br>".join(lines) + share


# --------------------------------------------------------------------------- Grafik 3

CAPITAL_NAMES = {"equity": "Eigenkapital", "debt": "Schulden", "cash": "Kasse (abgezogen)",
                 "research": "kapitalisierte F&E", "marketing": "kapitalisiertes Marketing"}


def return_tip(prev: dict | None, cur: dict, cost: float | None, financial: bool) -> str:
    """Tooltip des Renditepunkts: Rendite gegen Kapitalkosten und warum – Gewinn oder Kapital?"""
    key, name, cost_name = (("roe", "Eigenkapitalrendite", "Eigenkapitalkosten") if financial
                            else ("roc", "Kapitalrendite", "WACC"))
    lines = [f"<b>{cur['label']}: {name} {num(cur[key] * 100, 1)} %</b>"]
    if cost is not None:
        spread = (cur[key] - cost) * 100
        lines.append(f"{cost_name} {num(cost * 100, 1)} % → Abstand {coloured(spread, 1, ' %-Punkte')}")
    if prev is None or prev.get(key) is None or ttm(cur):
        return "<br>".join(lines)
    if financial:
        parts = [("Jahresüberschuss", prev["net_income"], cur["net_income"]),
                 ("Eigenkapital (Jahresbeginn)", prev["equity_prev"], cur["equity_prev"])]
    else:
        parts = [("Gewinn (EBIT nach Steuern, mit F&E und Marketing)", prev.get("roc_earnings"), cur.get("roc_earnings")),
                 ("Kapital (Jahresbeginn)", prev.get("roc_capital"), cur.get("roc_capital"))]
    if any(a is None or b is None for _, a, b in parts):
        return "<br>".join(lines)
    lines.append(grey(f"Warum? Vorjahr {num(prev[key] * 100, 1)} %:"))
    for i, (label, a, b) in enumerate(parts):
        change = year_change(a, b)
        good = (b >= a) if i == 0 else (b <= a)          # mehr Gewinn bzw. weniger Kapital erhöht die Rendite
        lines.append(f"{label} {amount(a / B)} → {amount(b / B)} "
                     f"<span style='color:{GREEN if good else RED}'><b>{change}</b></span>")
    if not financial and prev.get("capital") and cur.get("capital"):
        k = max(cur["capital"], key=lambda c: abs(cur["capital"][c] - prev["capital"].get(c, 0)))
        text = (f"Größte Änderung beim Kapital: {CAPITAL_NAMES[k]} "
                f"{amount(prev['capital'][k] / B)} → {amount(cur['capital'][k] / B)}")
        if k == "equity" and cur["capital"][k] < prev["capital"][k] and prev.get("buybacks"):
            text += f" (Aktienrückkäufe {prev['label']}: {amount(prev['buybacks'] / B)})"
        lines.append(grey(text))
    return "<br>".join(lines)


# --------------------------------------------------------------------------- Grafik 4


def solidity_tip(prev: dict | None, cur: dict) -> str:
    """Tooltip für Kasse und Schulden: Wie hat sich Kasse minus Schulden verändert und wohin floss das Geld?
    Veränderung = Free Cashflow − Ausschüttung + Übriges (Zinsen, Zukäufe, Wechselkurse …) – genau aufgehend."""
    net = (cur["cash_assets"] - cur["debt"]) / B
    lines = [f"<b>{cur['label']}: Kasse & Wertpapiere {amount(cur['cash_assets'] / B)} · Schulden "
             f"{amount(cur['debt'] / B)}</b>", f"Kasse − Schulden: {amount(net)}"]
    if prev is None or ttm(cur):
        return "<br>".join(lines)
    change = net - (prev["cash_assets"] - prev["debt"]) / B
    lines.append(grey(f"Warum? Veränderung zum Vorjahr: {amount(change, sign=True)}"))
    if cur.get("cash") is not None:
        rest = change - cur["cash"] / B + cur["payout"] / B
        lines += [f"Free Cashflow {coloured_amount(cur['cash'] / B)}",
                  f"Ausschüttung {coloured_amount(-cur['payout'] / B)}",
                  f"Übriges {coloured_amount(rest)}" + grey(" (z. B. langfristige Wertpapiere, Zukäufe, Zinsen)")]
    lines.append(grey(f"Kasse {amount((cur['cash_assets'] - prev['cash_assets']) / B, sign=True)}, "
                      f"Schulden {amount((cur['debt'] - prev['debt']) / B, sign=True)}"))
    return "<br>".join(lines)


# --------------------------------------------------------------------------- Grafik 5


def payout_tip(prev: dict | None, cur: dict, financial: bool, cash_name: str) -> str:
    """Tooltip der Ausschüttung: woraus sie besteht, ob der Cashflow sie deckt und woher eine Lücke kam."""
    lines = [f"<b>{cur['label']}: Ausschüttung {amount(cur['payout'] / B)}</b>",
             grey(f"Dividenden {amount(cur['dividends'] / B)} + Aktienrückkäufe {amount(cur['buybacks'] / B)}")]
    if cur.get("cash") is None:
        return "<br>".join(lines)
    gap = (cur["payout"] - cur["cash"]) / B
    if gap <= 0:
        lines.append(f"{cash_name} {amount(cur['cash'] / B)} → gedeckt, übrig {coloured_amount(-gap)}")
        return "<br>".join(lines)
    lines.append(f"{cash_name} {amount(cur['cash'] / B)} → Lücke <span style='color:{RED}'><b>{amount(gap)}</b></span>")
    if prev is not None and not financial and not ttm(cur):
        used_cash = (prev["cash_assets"] - cur["cash_assets"]) / B
        new_debt = (cur["debt"] - prev["debt"]) / B
        lines.append(grey(f"Warum möglich? Kasse {amount(-used_cash, sign=True)}, Schulden {amount(new_debt, sign=True)}"))
        if used_cash <= 0 and new_debt <= 0:
            lines.append(grey("Weder Kasse noch Schulden erklären die Lücke (übrige Posten nicht aufgeschlüsselt)."))
        else:
            lines.append("Bezahlt vor allem " + ("<b>aus der Kasse</b>" if used_cash >= new_debt
                                                  else "<b>mit neuen Schulden</b>"))
    return "<br>".join(lines)


# --------------------------------------------------------------------------- Jahresübersicht (aufklappbar)
#
# Dieselbe Zerlegung wie in den Tooltips, aber als ein Satz je Jahr in Markdown – für den Bereich „Warum hat sich
# … verändert?“ unter jeder Grafik. So sind alle Jahre auf einen Blick lesbar, auch ohne Maus.

BLOCK_NAMES = {"EBIT": "das EBIT", "Steuern": "die Steuern", "Investitionen": "die Investitionen",
               "Abschreibungen": "die Abschreibungen", "Working Capital": "das Working Capital"}


def block_phrase(name: str, value: float, prev: dict, cur: dict) -> str:
    """Ein Baustein als Satzteil, eine Ebene tiefer erklärt (EBIT: Umsatz und Marge; Working Capital: Zustand)."""
    text = f"{BLOCK_NAMES[name]} ({amount(value, sign=True)}"
    if name == "EBIT" and prev["revenue"] and cur["revenue"]:
        _, _, m0, m1 = revenue_and_margin(prev, cur, "ebit")
        text += f"; Umsatz {year_change(prev['revenue'], cur['revenue'])}, Marge {num(m0 * 100)} → {num(m1 * 100)} %"
    elif name == "Working Capital":
        def state(wc):
            return f"{amount(abs(wc) / B)} {'gebunden' if wc >= 0 else 'freigesetzt'}"
        text += f"; {state(cur['delta_wc'])}, Vorjahr {state(prev['delta_wc'])}"
    return text + ")"


def moved(change: float) -> str:
    if abs(change) < 0.0005:                          # unter 0,5 Mio. $
        return "praktisch unverändert"
    return f"{'stieg' if change > 0 else 'sank'} um {amount(abs(change))}"


def cash_story(prev: dict, cur: dict, financial: bool, cash_name: str) -> str | None:
    """Ein Satz: Wie hat sich der Cashflow verändert und welcher Baustein war der wichtigste?"""
    if prev.get("cash") is None or cur.get("cash") is None:
        return None
    change = (cur["cash"] - prev["cash"]) / B
    label = year_change(prev["cash"], cur["cash"])
    text = (f"**{cur['label']}:** {amount(cur['cash'] / B)}"
            + ("" if label.endswith("$") else f" ({label})") + f" – {moved(change)}")
    if abs(change) < 0.0005:
        return text + "."
    if financial:
        from_revenue, from_margin, m0, m1 = revenue_and_margin(prev, cur, "cash")
        if abs(from_margin) >= abs(from_revenue):
            return text + f", vor allem durch die Nettomarge ({num(m0 * 100)} → {num(m1 * 100)} %, {amount(from_margin, sign=True)})."
        return (text + f", vor allem durch den Umsatz ({year_change(prev['revenue'], cur['revenue'])}, "
                f"{amount(from_revenue, sign=True)}).")
    if not (has_blocks(prev) and has_blocks(cur)):
        return text + "."
    blocks = sorted(fcff_blocks(prev, cur), key=lambda b: -abs(b[1]))
    (name, value), rest = blocks[0], blocks[1:]
    text += f", vor allem durch {block_phrase(name, value, prev, cur)}"
    second = next((b for b in rest if abs(b[1]) >= 0.25 * abs(change) and abs(b[1]) >= 0.0005), None)
    if second:
        phrase = block_phrase(second[0], second[1], prev, cur)
        plural = second[0] in ("Steuern", "Investitionen", "Abschreibungen")
        text += (f"; außerdem {phrase}" if second[1] * change > 0
                 else f"; {phrase} {'wirkten' if plural else 'wirkte'} dagegen")
    return text + "."


def return_story(prev: dict, cur: dict, cost: float | None, financial: bool) -> str | None:
    """Ein Satz: Rendite, Abstand zu den Kapitalkosten und ob Gewinn oder Kapital die Veränderung trieb."""
    key, short = ("roe", "den Eigenkapitalkosten") if financial else ("roc", "dem WACC")
    r0, r1 = prev.get(key), cur.get(key)
    if r0 is None or r1 is None:
        return None
    text = f"**{cur['label']}:** {num(r1 * 100)} % (Vorjahr {num(r0 * 100)} %)"
    if cost is not None:
        spread = (r1 - cost) * 100
        text += f", {num(abs(spread))} %-Punkte {'über' if spread >= 0 else 'unter'} {short}"
    if abs(r1 - r0) < 0.01:
        return text + " – praktisch unverändert."
    if financial:
        parts = [("Jahresüberschuss", prev.get("net_income"), cur.get("net_income")),
                 ("Eigenkapital", prev.get("equity_prev"), cur.get("equity_prev"))]
    else:
        parts = [("Gewinn", prev.get("roc_earnings"), cur.get("roc_earnings")),
                 ("Kapital", prev.get("roc_capital"), cur.get("roc_capital"))]
    if any(a is None or b is None for _, a, b in parts):
        return text + "."
    (earn_name, e0, e1), (cap_name, c0, c1) = parts
    if min(e0, e1, c0, c1) <= 0:
        return text + f" – {earn_name} {amount(e0 / B)} → {amount(e1 / B)}, {cap_name} {amount(c0 / B)} → {amount(c1 / B)}."
    from_earnings, from_capital = math.log(e1 / e0), -math.log(c1 / c0)
    small, large = sorted((abs(from_earnings), abs(from_capital)))
    if small >= 0.75 * large:
        reason = (f"{earn_name} ({year_change(e0, e1)}) und {cap_name} ({year_change(c0, c1)}) wirkten etwa "
                  "gleich stark")
    elif abs(from_earnings) > abs(from_capital):
        reason = f"vor allem durch den {'höheren' if e1 > e0 else 'niedrigeren'} {earn_name} ({year_change(e0, e1)})"
    else:
        reason = f"vor allem durch das {'kleinere' if c1 < c0 else 'größere'} {cap_name} ({year_change(c0, c1)})"
        if (c1 < c0 and not financial and cur.get("capital") and prev.get("capital") and prev.get("buybacks")
                and cur["capital"].get("equity", 0) < prev["capital"].get("equity", 0)):
            reason += f", unter anderem nach Aktienrückkäufen von {amount(prev['buybacks'] / B)}"
    return text + f" – {reason}."


def solidity_story(prev: dict, cur: dict) -> str:
    """Ein Satz: Wie hat sich Kasse minus Schulden verändert und wohin floss das Geld?"""
    net = (cur["cash_assets"] - cur["debt"]) / B
    change = net - (prev["cash_assets"] - prev["debt"]) / B
    text = f"**{cur['label']}:** Kasse − Schulden {amount(net)} – {moved(change)}"
    if cur.get("cash") is None:
        return text + "."
    rest = change - cur["cash"] / B + cur["payout"] / B
    return (text + f": Free Cashflow {amount(cur['cash'] / B, sign=True)}, Ausschüttung "
            f"{amount(-cur['payout'] / B, sign=True)}, Übriges {amount(rest, sign=True)} (Kasse "
            f"{amount((cur['cash_assets'] - prev['cash_assets']) / B, sign=True)}, Schulden "
            f"{amount((cur['debt'] - prev['debt']) / B, sign=True)}).")


def payout_story(prev: dict, cur: dict, financial: bool, cash_name: str) -> str:
    """Ein Satz: Wie viel wurde ausgeschüttet, war es gedeckt und woher kam eine Lücke?"""
    if cur["payout"] < 0.05 * B:
        return (f"**{cur['label']}:** keine Ausschüttung (Vorjahr {amount(prev['payout'] / B)})"
                + (f" – der {cash_name} war negativ ({amount(cur['cash'] / B)})."
                   if cur.get("cash") is not None and cur["cash"] < 0 else "."))
    text = (f"**{cur['label']}:** {amount(cur['payout'] / B)} ausgeschüttet (Vorjahr {amount(prev['payout'] / B)}; "
            f"Dividenden {amount(cur['dividends'] / B)}, Rückkäufe {amount(cur['buybacks'] / B)})")
    if cur.get("cash") is None:
        return text + "."
    gap = (cur["payout"] - cur["cash"]) / B
    if gap <= 0:
        return text + f" – aus dem {cash_name} gedeckt, {amount(-gap)} blieben übrig."
    text += f" – {amount(gap)} mehr als der {cash_name}"
    if financial:
        return text + "."
    used_cash = (prev["cash_assets"] - cur["cash_assets"]) / B
    new_debt = (cur["debt"] - prev["debt"]) / B
    if used_cash <= 0 and new_debt <= 0:
        return text + "; weder Kasse noch Schulden erklären die Lücke."
    return text + (f", bezahlt vor allem aus der Kasse ({amount(-used_cash, sign=True)})." if used_cash >= new_debt else
                   f", bezahlt vor allem mit neuen Schulden ({amount(new_debt, sign=True)}).")