"""Ausreißer in den Diagrammen des Investment-Checks erkennen und in ihre Bausteine zerlegen.

Reine Rechenlogik ohne Datenbank und ohne Streamlit – dadurch testbar. Erklärt wird das WAS (welcher Baustein
hat sich wie stark verändert), nicht das WARUM: Gründe wie eine Steuerreform, ein Produktzyklus oder eine Übernahme
stehen in den Geschäftsberichten, nicht in den Zahlen der Datenbank. Die Grenzen sind Annahmen dieser Arbeit:

- Ausreißer:   Veränderung zum Vorjahr um mindestens 30 % (bei negativem oder sehr kleinem Vorjahr: Vorzeichen-
               wechsel genügt) UND mindestens 2 % des Umsatzes, damit kleine Beträge nicht auffallen.
- Rendite:     Veränderung um mindestens 30 % und mindestens 5 Prozentpunkte.
- Kasse/Schulden: wie Ausreißer, aber mindestens 5 % des Umsatzes.
- Ausschüttung: mehr ausgeschüttet als der Cashflow des Jahres, Lücke mindestens 2 % des Umsatzes.
- Je Diagramm höchstens zwei Kästen (die größten). Sichtbar ist ein Satz (short), die Zerlegung zum Aufklappen.
  Im Diagramm wird das Jahr farbig hervorgehoben. Folgt auf einen Sprung im nächsten Jahr die Gegenbewegung,
  wird beides in einem Kasten erklärt (Einmaleffekt).
Die letzte Säule (TTM) überlappt mit dem letzten Geschäftsjahr und wird nicht geprüft.
"""

import math
from dataclasses import dataclass

JUMP = 0.30                 # Veränderung zum Vorjahr, ab der ein Wert als Ausreißer gilt
MIN_SHARE = 0.02            # … und mindestens dieser Anteil am Umsatz
MIN_SHARE_BALANCE = 0.05    # Kasse und Schulden: mindestens 5 % des Umsatzes
MIN_POINTS = 0.05           # Rendite: mindestens 5 Prozentpunkte
MAX_NOTES = 2               # höchstens so viele Kästen je Diagramm
NUMBERS = "①②③④⑤⑥⑦⑧⑨⑩"


@dataclass
class Note:
    label: str          # Spalte im Diagramm, z. B. "2018"
    title: str          # fett: was ist auffällig
    short: str          # ein Satz: das Wichtigste aus der Zerlegung (immer sichtbar)
    text: str           # Zerlegung in Bausteine (zum Aufklappen)
    score: float        # Größe des Ausreißers (für die Auswahl der größten)
    number: str = ""    # ①, ②, … – fortlaufend vergeben (nur noch in Tests und zur Zuordnung genutzt)


# --------------------------------------------------------------------------- Formatierung


def num(x: float, digits: int = 1) -> str:
    """Deutsches Zahlenformat: 1234.5 -> '1.234,5'."""
    return f"{x:,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def mrd(x: float) -> str:
    return f"{'−' if x < 0 else ''}{num(abs(x) / 1e9)} Mrd. $"


def plus_mrd(x: float) -> str:
    return f"{'+' if x >= 0 else '−'}{num(abs(x) / 1e9)} Mrd. $"


def pct(x: float, digits: int = 0) -> str:
    return f"{'−' if x < 0 else ''}{num(abs(x) * 100, digits)} %"


def plus_pct(x: float, digits: int = 0) -> str:
    return f"{'+' if x >= 0 else '−'}{num(abs(x) * 100, digits)} %"


# --------------------------------------------------------------------------- Erkennung


def full_years(years: list[dict]) -> list[dict]:
    return [y for y in years if not y["label"].startswith("TTM")]


def relative(prev: float, cur: float) -> float | None:
    """Veränderung zum Vorjahr; None, wenn ein Wert nicht positiv ist – dann ist eine Prozentzahl irreführend
    (von +13 auf −6 wären −147 %), und der Text nennt stattdessen den Betrag."""
    return cur / prev - 1 if prev > 0 and cur > 0 else None


def is_jump(prev: float | None, cur: float | None, revenue: float, min_share: float = MIN_SHARE) -> bool:
    if prev is None or cur is None or not revenue:
        return False
    change = cur - prev
    if abs(change) < min_share * abs(revenue):
        return False
    if prev <= 0 or cur <= 0:                    # Vorzeichenwechsel oder negatives Vorjahr: der Betrag entscheidet
        return True
    return abs(change) / prev >= JUMP


def pick(notes: list[Note]) -> list[Note]:
    """Die größten Ausreißer, in der Reihenfolge der Jahre."""
    chosen = sorted(notes, key=lambda n: -n.score)[:MAX_NOTES]
    return sorted(chosen, key=lambda n: n.label)


def number_notes(groups: list[list[Note]]) -> None:
    """Fortlaufende Nummern über alle Diagramme einer Seite."""
    k = 0
    for notes in groups:
        for note in notes:
            note.number = NUMBERS[k] if k < len(NUMBERS) else f"({k + 1})"
            k += 1


# --------------------------------------------------------------------------- Grafik 2: Cashflow


def fcff_blocks(prev: dict, cur: dict) -> list[tuple[str, float]]:
    """Beitrag jedes Bausteins zur Veränderung des FCFF. FCFF = EBIT − Steuern − CapEx + Abschreibungen
    − Zunahme Working Capital (3.6, Tab. 5.2); die Beiträge ergeben zusammen genau die Veränderung."""
    return [("EBIT", cur["ebit"] - prev["ebit"]),
            ("Steuern", -(cur["taxes"] - prev["taxes"])),
            ("Investitionen (CapEx)", -(cur["capex"] - prev["capex"])),
            ("Abschreibungen", cur["depreciation"] - prev["depreciation"]),
            ("Working Capital", -(cur["delta_wc"] - prev["delta_wc"]))]


def wc_text(delta_wc: float) -> str:
    """Zunahme des Working Capitals bindet Geld, Abnahme setzt es frei."""
    return f"band {mrd(delta_wc)}" if delta_wc >= 0 else f"setzte {mrd(-delta_wc)} frei"


def level_text(name: str, prev: dict, cur: dict) -> str:
    """Der Baustein selbst im Vorjahr und im Jahr – damit man die Zahl nachprüfen kann."""
    if name == "Working Capital":
        return (f"Das Working Capital {wc_text(cur['delta_wc'])} (Vorjahr: {wc_text(prev['delta_wc'])})")
    key = {"EBIT": "ebit", "Steuern": "taxes", "Investitionen (CapEx)": "capex",
           "Abschreibungen": "depreciation"}[name]
    return f"{name} {mrd(prev[key])} → {mrd(cur[key])}"


def has_fcff_blocks(y: dict) -> bool:
    return all(y.get(k) is not None for k in ("ebit", "taxes", "capex", "depreciation", "delta_wc", "cash"))


def cash_notes(years: list[dict], financial: bool, cash_name: str) -> list[Note]:
    """Sprünge im Free Cashflow (FCFF) bzw. Jahresüberschuss (Finanzwerte) und ihr größter Treiber."""
    rows = full_years(years)
    jumps = [i for i in range(1, len(rows))
             if is_jump(rows[i - 1]["cash"], rows[i]["cash"], rows[i]["revenue"])
             and (financial or (has_fcff_blocks(rows[i - 1]) and has_fcff_blocks(rows[i])))]
    notes, used = [], set()
    for i in jumps:
        if i in used:
            continue
        prev, cur = rows[i - 1], rows[i]
        change = cur["cash"] - prev["cash"]
        rel = relative(prev["cash"], cur["cash"])
        title = (f"{cur['label']}: {cash_name} {plus_pct(rel) if rel is not None else plus_mrd(change)} "
                 f"auf {mrd(cur['cash'])}")
        if financial:
            text = net_income_text(prev, cur)
            short = text.rsplit(". ", 1)[-1].replace("**", "").replace("Den größeren Anteil hatte", "Vor allem durch")
        else:
            blocks = fcff_blocks(prev, cur)
            name, contribution = max(blocks, key=lambda b: abs(b[1]))
            others = [f"{n} {plus_mrd(c)}" for n, c in blocks if n != name and abs(c) >= 0.1 * abs(change)]
            short = f"Größter Treiber: {name} ({plus_mrd(contribution)})."
            text = (f"Größter Treiber: **{name}** ({plus_mrd(contribution)}). {level_text(name, prev, cur)}."
                    + (f" Weitere Beiträge: {', '.join(others)}." if others else "")
                    + f" Ohne die Veränderung bei diesem Baustein hätte der {cash_name} bei rund "
                      f"{mrd(cur['cash'] - contribution)} gelegen.")
        nxt = rows[i + 1] if i + 1 < len(rows) else None
        if nxt is not None and i + 1 in jumps and (nxt["cash"] - cur["cash"]) * change < 0:    # Gegenbewegung
            used.add(i + 1)
            title += f", {nxt['label']} wieder {mrd(nxt['cash'])}"
            if not financial and has_fcff_blocks(nxt):
                back_name, back = max(fcff_blocks(cur, nxt), key=lambda b: abs(b[1]))
                one_off = back_name == name and back * contribution < 0
                text += (f" {nxt['label']}: größter Treiber {back_name} ({plus_mrd(back)})"
                         + (" – derselbe Baustein in die Gegenrichtung, also ein Einmaleffekt." if one_off else "."))
                if one_off:
                    short = short[:-1] + f", {nxt['label']} umgekehrt – ein Einmaleffekt."
        notes.append(Note(cur["label"], title + ".", short, text, abs(change) / abs(cur["revenue"])))
    return pick(notes)


def net_income_text(prev: dict, cur: dict) -> str:
    """Jahresüberschuss = Umsatz × Nettomarge: Anteil des Umsatzes und Anteil der Marge an der Veränderung."""
    m0, m1 = prev["cash"] / prev["revenue"], cur["cash"] / cur["revenue"]
    from_revenue = (cur["revenue"] - prev["revenue"]) * m0
    from_margin = cur["revenue"] * (m1 - m0)
    main = "die **Nettomarge**" if abs(from_margin) >= abs(from_revenue) else "der **Umsatz**"
    return (f"Umsatz {mrd(prev['revenue'])} → {mrd(cur['revenue'])} (Beitrag {plus_mrd(from_revenue)}), "
            f"Nettomarge {pct(m0, 1)} → {pct(m1, 1)} (Beitrag {plus_mrd(from_margin)}). "
            f"Den größeren Anteil hatte {main}.")


# --------------------------------------------------------------------------- Grafik 3: Rendite


CAPITAL_NAMES = {"equity": "Eigenkapital", "debt": "Schulden", "cash": "Kasse (wird abgezogen)",
                 "research": "kapitalisierte Forschung"}


def return_notes(years: list[dict], financial: bool) -> list[Note]:
    """Sprünge der Kapitalrendite (ROC) bzw. Eigenkapitalrendite (ROE): Lag es am Gewinn oder am Kapital?"""
    key, name = ("roe", "Eigenkapitalrendite") if financial else ("roc", "Kapitalrendite")
    rows = full_years(years)
    notes = []
    for i in range(1, len(rows)):
        prev, cur = rows[i - 1], rows[i]
        r0, r1 = prev.get(key), cur.get(key)
        if r0 is None or r1 is None or abs(r1 - r0) < MIN_POINTS or (r0 > 0 and abs(r1 - r0) / r0 < JUMP):
            continue
        if financial:
            parts = [("Jahresüberschuss", prev["net_income"], cur["net_income"]),
                     ("Eigenkapital zu Jahresbeginn", prev["equity_prev"], cur["equity_prev"])]
        else:
            parts = [("Gewinn (EBIT nach Steuern, mit F&E)", prev["roc_earnings"], cur["roc_earnings"]),
                     ("eingesetztes Kapital zu Jahresbeginn", prev["roc_capital"], cur["roc_capital"])]
        if any(a is None or b is None for _, a, b in parts):
            continue
        lines = [f"{n} {mrd(a)} → {mrd(b)}" + (f" ({plus_pct(b / a - 1)})" if a > 0 and b > 0 else "")
                 for n, a, b in parts]
        text = "; ".join(lines) + "."
        (_, e0, e1), (_, c0, c1) = parts
        short = f"Gewinn {mrd(e0)} → {mrd(e1)}, Kapital {mrd(c0)} → {mrd(c1)}."
        if min(e0, e1, c0, c1) > 0:              # Anteil am Sprung über die Logarithmen: ln(R) = ln(Gewinn) − ln(Kapital)
            from_earnings, from_capital = math.log(e1 / e0), -math.log(c1 / c0)
            small, large = sorted((abs(from_earnings), abs(from_capital)))
            short = ("Gewinn und Kapital trugen etwa gleich viel dazu bei." if small >= 0.75 * large else
                     f"Vor allem durch den {'höheren' if e1 > e0 else 'niedrigeren'} Gewinn "
                     f"({plus_pct(e1 / e0 - 1)})." if abs(from_earnings) > abs(from_capital) else
                     f"Vor allem durch das {'kleinere' if c1 < c0 else 'größere'} Kapital ({plus_pct(c1 / c0 - 1)}).")
            text += (" Gewinn und Kapital trugen etwa gleich viel dazu bei." if small >= 0.75 * large else
                     " Den größeren Anteil hatte der **Gewinn**." if abs(from_earnings) > abs(from_capital) else
                     " Den größeren Anteil hatte das **Kapital**.")
        if not financial and prev.get("capital") and cur.get("capital"):
            k = max(cur["capital"], key=lambda c: abs(cur["capital"][c] - prev["capital"].get(c, 0)))
            text += (f" Beim Kapital änderte sich am stärksten: {CAPITAL_NAMES[k]} "
                     f"{mrd(prev['capital'][k])} → {mrd(cur['capital'][k])}.")
            if k == "equity" and cur["capital"][k] < prev["capital"][k] and prev.get("buybacks"):
                text += f" Im Geschäftsjahr {prev['label']} flossen {mrd(prev['buybacks'])} in Aktienrückkäufe."
        title = f"{cur['label']}: {name} von {pct(r0)} auf {pct(r1)}."
        notes.append(Note(cur["label"], title, short, text, abs(r1 - r0)))
    return pick(notes)


# --------------------------------------------------------------------------- Grafik 4: Kasse und Schulden


def solidity_notes(years: list[dict]) -> list[Note]:
    """Sprünge bei Kasse & Wertpapieren oder Schulden und wie sich die Nettoposition dadurch verändert hat."""
    rows = full_years(years)
    notes = []
    for i in range(1, len(rows)):
        prev, cur = rows[i - 1], rows[i]
        moved = [(n, k) for n, k in (("Schulden", "debt"), ("Kasse & Wertpapiere", "cash_assets"))
                 if is_jump(prev[k], cur[k], cur["revenue"], MIN_SHARE_BALANCE)]
        if not moved:
            continue
        text = "; ".join(f"{n} {mrd(prev[k])} → {mrd(cur[k])} ({plus_mrd(cur[k] - prev[k])})" for n, k in moved)
        net0, net1 = prev["cash_assets"] - prev["debt"], cur["cash_assets"] - cur["debt"]
        short = f"Kasse minus Schulden: {mrd(net0)} → {mrd(net1)}."
        text += (f". Kasse minus Schulden: {mrd(net0)} → {mrd(net1)}."
                 + (" Seitdem übersteigen die Schulden die Kasse." if net0 >= 0 > net1 else
                    " Seitdem übersteigt die Kasse die Schulden." if net1 >= 0 > net0 else ""))
        if (cur.get("cash") is not None
                and cur["payout"] - max(cur["cash"], 0) >= MIN_SHARE * abs(cur["revenue"])):
            text += " Im selben Jahr wurde mehr ausgeschüttet als verdient (siehe Ausschüttung)."
        title = f"{cur['label']}: " + " und ".join(f"{n} {plus_mrd(cur[k] - prev[k])}" for n, k in moved) + "."
        score = max(abs(cur[k] - prev[k]) for _, k in moved) / abs(cur["revenue"])
        notes.append(Note(cur["label"], title, short, text, score))
    return pick(notes)


# --------------------------------------------------------------------------- Grafik 5: Ausschüttung


def payout_notes(years: list[dict], financial: bool, cash_name: str) -> list[Note]:
    """Jahre, in denen mehr ausgeschüttet wurde als der Cashflow hergab – und woher das Geld kam."""
    rows = full_years(years)
    notes = []
    for i, cur in enumerate(rows):
        if cur.get("cash") is None or not cur["revenue"]:
            continue
        gap = cur["payout"] - max(cur["cash"], 0)
        if cur["payout"] <= cur["cash"] or gap < MIN_SHARE * abs(cur["revenue"]):
            continue
        title = (f"{cur['label']}: {mrd(cur['payout'])} ausgeschüttet bei {mrd(cur['cash'])} {cash_name} – "
                 f"Lücke {mrd(gap)}.")
        text = f"Davon Dividenden {mrd(cur['dividends'])} und Aktienrückkäufe {mrd(cur['buybacks'])}."
        short = text
        prev = rows[i - 1] if i > 0 else None
        if prev is not None and not financial:
            used_cash = prev["cash_assets"] - cur["cash_assets"]
            new_debt = cur["debt"] - prev["debt"]
            text += (f" Kasse & Wertpapiere {mrd(prev['cash_assets'])} → {mrd(cur['cash_assets'])}, "
                     f"Schulden {mrd(prev['debt'])} → {mrd(cur['debt'])}.")
            if used_cash <= 0 and new_debt <= 0:
                short = "Weder Kasse noch Schulden erklären die Lücke."
                text += (" Weder Kasse noch Schulden erklären die Lücke; die übrigen Posten des Cashflows "
                         "(z. B. Zukäufe, Verkäufe von Geschäftsteilen) sind hier nicht aufgeschlüsselt.")
            else:
                short = ("Bezahlt vor allem aus der Kasse." if used_cash >= new_debt else
                         "Bezahlt vor allem mit neuen Schulden.")
                text += (" Bezahlt wurde die Lücke vor allem **aus der Kasse**." if used_cash >= new_debt else
                         " Bezahlt wurde die Lücke vor allem **mit neuen Schulden**.")
        notes.append(Note(cur["label"], title, short, text, gap / abs(cur["revenue"])))
    return pick(notes)