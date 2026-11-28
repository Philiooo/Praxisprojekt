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

GREEN, RED, GREY = "#97C459", "#F09595", "#8FA8C8"
B = 1e9


# --------------------------------------------------------------------------- Formatierung


def num(x: float, digits: int = 1) -> str:
    """Deutsches Zahlenformat mit echtem Minuszeichen: -1234.5 -> '−1.234,5'."""
    text = f"{abs(x):,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"−{text}" if x < 0 and round(abs(x), digits) else text


def signed(x: float, digits: int = 1) -> str:
    return f"{'+' if x >= 0 else '−'}{num(abs(x), digits)}"


def coloured(x: float, digits: int = 1, suffix: str = "") -> str:
    """Beitrag grün (erhöht) oder rot (senkt)."""
    return f"<span style='color:{GREEN if x >= 0 else RED}'><b>{signed(x, digits)}{suffix}</b></span>"


def grey(text: str) -> str:
    return f"<span style='color:{GREY}'>{text}</span>"


def year_change(prev: float | None, cur: float | None, cap: float = 2.0) -> str:
    """Veränderung zum Vorjahr als Text. Prozent nur, wenn beide Jahre positiv sind: Bei negativem Vorjahr dreht
    die Division das Vorzeichen um (von −29 auf −9 Mrd. $ wären −69 %, obwohl der Verlust kleiner wurde). Sonst die
    Richtung in Worten oder der Betrag – so heißt „+“ immer besser und „−“ immer schlechter."""
    if prev is None or cur is None:
        return ""
    if prev > 0 and cur > 0:
        change = cur / prev - 1
        if change > cap:
            return f"> +{num(cap * 100, 0)} %"
        return f"{signed(change * 100, 0)} %"
    if prev > 0:
        return "ins Minus"
    if cur > 0:
        return "ins Plus"
    return f"{signed((cur - prev) / B, 0)} Mrd. $"


def ttm(y: dict) -> bool:
    return y["label"].startswith("TTM")


# --------------------------------------------------------------------------- Grafik 2


def revenue_tip(prev: dict | None, cur: dict) -> str:
    head = f"<b>{cur['label']}: Umsatz {num(cur['revenue'] / B)} Mrd. $</b>"
    if prev is None or ttm(cur):
        return head + ("<br>" + grey("letzte vier Quartale") if ttm(cur) else "")
    return head + f" ({year_change(prev['revenue'], cur['revenue'])})<br>" + grey(
        f"Vorjahr: {num(prev['revenue'] / B)} Mrd. $")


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
            return f"{num(abs(wc) / B)} {'gebunden' if wc >= 0 else 'freigesetzt'}"
        return grey(f" ({state(cur['delta_wc'])}, Vorjahr {state(prev['delta_wc'])})")
    return ""


def cash_tip(prev: dict | None, cur: dict, financial: bool, cash_name: str) -> str:
    """Tooltip der Cashflow-Säule: Betrag, Veränderung und warum – Bausteine nach Größe sortiert."""
    if cur["cash"] is None:
        return f"<b>{cur['label']}: {cash_name} nicht bestimmbar</b>"
    head = f"<b>{cur['label']}: {cash_name} {num(cur['cash'] / B)} Mrd. $</b>"
    share = (f"<br>{grey('Anteil am Umsatz' if not financial else 'Nettomarge')}: "
             f"{num(cur['cash'] / cur['revenue'] * 100, 0)} %" if cur["revenue"] else "")
    if ttm(cur):
        return head + share + "<br>" + grey("letzte vier Quartale – überlappt mit dem letzten Geschäftsjahr")
    if prev is None or prev["cash"] is None:
        return head + share
    change = (cur["cash"] - prev["cash"]) / B
    label = year_change(prev["cash"], cur["cash"])
    lines = [head + ("" if label.endswith("$") else f" ({label})"),          # Betrag steht ohnehin darunter
             grey(f"Warum? Veränderung zum Vorjahr: {signed(change)} Mrd. $")]
    if financial:
        from_revenue, from_margin, m0, m1 = revenue_and_margin(prev, cur, "cash")
        lines += [f"Umsatz {coloured(from_revenue)}" + grey(f" ({year_change(prev['revenue'], cur['revenue'])})"),
                  f"Nettomarge {coloured(from_margin)}" + grey(f" ({num(m0 * 100)} → {num(m1 * 100)} %)")]
    elif has_blocks(prev) and has_blocks(cur):
        for name, value in sorted(fcff_blocks(prev, cur), key=lambda b: -abs(b[1])):
            if abs(value) >= 0.05:                       # unter 0,05 Mrd. $ wäre „±0,0“ – weglassen
                lines.append(f"{name} {coloured(value)}{detail(name, prev, cur)}")
    return "<br>".join(lines) + share


# --------------------------------------------------------------------------- Grafik 3

CAPITAL_NAMES = {"equity": "Eigenkapital", "debt": "Schulden", "cash": "Kasse (abgezogen)",
                 "research": "kapitalisierte F&E"}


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
        parts = [("Gewinn (EBIT nach Steuern, mit F&E)", prev.get("roc_earnings"), cur.get("roc_earnings")),
                 ("Kapital (Jahresbeginn)", prev.get("roc_capital"), cur.get("roc_capital"))]
    if any(a is None or b is None for _, a, b in parts):
        return "<br>".join(lines)
    lines.append(grey(f"Warum? Vorjahr {num(prev[key] * 100, 1)} %:"))
    for i, (label, a, b) in enumerate(parts):
        change = year_change(a, b)
        good = (b >= a) if i == 0 else (b <= a)          # mehr Gewinn bzw. weniger Kapital erhöht die Rendite
        lines.append(f"{label} {num(a / B)} → {num(b / B)} Mrd. $ "
                     f"<span style='color:{GREEN if good else RED}'><b>{change}</b></span>")
    if not financial and prev.get("capital") and cur.get("capital"):
        k = max(cur["capital"], key=lambda c: abs(cur["capital"][c] - prev["capital"].get(c, 0)))
        text = (f"Größte Änderung beim Kapital: {CAPITAL_NAMES[k]} "
                f"{num(prev['capital'][k] / B)} → {num(cur['capital'][k] / B)}")
        if k == "equity" and cur["capital"][k] < prev["capital"][k] and prev.get("buybacks"):
            text += f" (Aktienrückkäufe {prev['label']}: {num(prev['buybacks'] / B)})"
        lines.append(grey(text))
    return "<br>".join(lines)


# --------------------------------------------------------------------------- Grafik 4


def solidity_tip(prev: dict | None, cur: dict) -> str:
    """Tooltip für Kasse und Schulden: Wie hat sich Kasse minus Schulden verändert und wohin floss das Geld?
    Veränderung = Free Cashflow − Ausschüttung + Übriges (Zinsen, Zukäufe, Wechselkurse …) – genau aufgehend."""
    net = (cur["cash_assets"] - cur["debt"]) / B
    lines = [f"<b>{cur['label']}: Kasse & Wertpapiere {num(cur['cash_assets'] / B)} · Schulden "
             f"{num(cur['debt'] / B)} Mrd. $</b>", f"Kasse − Schulden: {num(net)} Mrd. $"]
    if prev is None or ttm(cur):
        return "<br>".join(lines)
    change = net - (prev["cash_assets"] - prev["debt"]) / B
    lines.append(grey(f"Warum? Veränderung zum Vorjahr: {signed(change)} Mrd. $"))
    if cur.get("cash") is not None:
        rest = change - cur["cash"] / B + cur["payout"] / B
        lines += [f"Free Cashflow {coloured(cur['cash'] / B)}",
                  f"Ausschüttung {coloured(-cur['payout'] / B)}",
                  f"Übriges {coloured(rest)}" + grey(" (z. B. langfristige Wertpapiere, Zukäufe, Zinsen)")]
    lines.append(grey(f"Kasse {signed((cur['cash_assets'] - prev['cash_assets']) / B)}, "
                      f"Schulden {signed((cur['debt'] - prev['debt']) / B)} Mrd. $"))
    return "<br>".join(lines)


# --------------------------------------------------------------------------- Grafik 5


def payout_tip(prev: dict | None, cur: dict, financial: bool, cash_name: str) -> str:
    """Tooltip der Ausschüttung: woraus sie besteht, ob der Cashflow sie deckt und woher eine Lücke kam."""
    lines = [f"<b>{cur['label']}: Ausschüttung {num(cur['payout'] / B)} Mrd. $</b>",
             grey(f"Dividenden {num(cur['dividends'] / B)} + Aktienrückkäufe {num(cur['buybacks'] / B)}")]
    if cur.get("cash") is None:
        return "<br>".join(lines)
    gap = (cur["payout"] - cur["cash"]) / B
    if gap <= 0:
        lines.append(f"{cash_name} {num(cur['cash'] / B)} → gedeckt, übrig {coloured(-gap)} Mrd. $")
        return "<br>".join(lines)
    lines.append(f"{cash_name} {num(cur['cash'] / B)} → Lücke <span style='color:{RED}'><b>{num(gap)}</b></span> Mrd. $")
    if prev is not None and not financial and not ttm(cur):
        used_cash = (prev["cash_assets"] - cur["cash_assets"]) / B
        new_debt = (cur["debt"] - prev["debt"]) / B
        lines.append(grey(f"Warum möglich? Kasse {signed(-used_cash)}, Schulden {signed(new_debt)} Mrd. $"))
        if used_cash <= 0 and new_debt <= 0:
            lines.append(grey("Weder Kasse noch Schulden erklären die Lücke (übrige Posten nicht aufgeschlüsselt)."))
        else:
            lines.append("Bezahlt vor allem " + ("<b>aus der Kasse</b>" if used_cash >= new_debt
                                                  else "<b>mit neuen Schulden</b>"))
    return "<br>".join(lines)