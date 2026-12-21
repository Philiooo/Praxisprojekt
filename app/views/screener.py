"""Seite „Bewertungsübersicht“: Wie ordnet das Modell alle Unternehmen des S&P 500 an einem Stichtag ein?

Einteilung nach der Abweichung zwischen fairem Wert und Kurs (±20 %, WI Tab. 6.3). Eine Zeile anklicken öffnet
das Unternehmen im Investment-Check. Rechnen und Speichern: app/pipeline/screener.py.
"""

from datetime import date, datetime, timezone
from statistics import median as middle

import pandas as pd
import streamlit as st

from app.pipeline.screener import OVER, SLIGHTLY_OVER, SLIGHTLY_UNDER, UNDER, load_results, screen
from app.views.charts import de
from app.views.state import as_stichtag, require_database

COLUMNS = {
    "ticker": st.column_config.TextColumn("Ticker"),
    "name": st.column_config.TextColumn("Unternehmen", width="large"),
    "sector": st.column_config.TextColumn("Sektor"),
    "path": st.column_config.TextColumn("Pfad"),
    "market_price": st.column_config.NumberColumn("Kurs", format="%.2f $"),
    "intrinsic_value": st.column_config.NumberColumn("Fairer Wert", format="%.2f $"),
    "difference": st.column_config.NumberColumn("Abweichung", format="%+.1f %%",
                                                help="Fairer Wert ÷ Kurs − 1: positiv = Kurs liegt unter dem Wert"),
}


def table(rows: list[dict], key: str) -> None:
    """Tabelle mit Auswahl: Eine angeklickte Zeile öffnet das Unternehmen im Investment-Check."""
    if not rows:
        st.caption("Keine Unternehmen in dieser Gruppe.")
        return
    frame = pd.DataFrame([{**r, "difference": r["difference_percent"] * 100} for r in rows])[list(COLUMNS)]
    event = st.dataframe(frame, column_config=COLUMNS, hide_index=True, width="stretch", key=key,
                         on_select="rerun", selection_mode="single-row")
    if event.selection.rows:
        ticker = frame.iloc[event.selection.rows[0]]["ticker"]
        if st.button(f"{ticker} im Investment-Check öffnen →", key=f"{key}_open", type="primary"):
            st.session_state.request = dict(ticker=ticker, day=st.session_state.screen_day, beta=None, ratio=None,
                                            save=False, saved=False)
            st.switch_page("views/check.py")


# --------------------------------------------------------------------------- Eingaben

st.title("Bewertungsübersicht")
st.caption("Alle Mitglieder des S&P 500 am Stichtag, bewertet mit demselben Modell wie der Investment-Check. "
           "Einteilung nach der Abweichung zwischen fairem Wert und Kurs, Grenzen ±20 %.")
db = require_database()
left, right = st.columns([2, 1], vertical_alignment="bottom")
chosen = left.date_input("Stichtag", value=st.session_state.get("screen_day", date(2024, 10, 16)),
                         format="DD.MM.YYYY")
if right.button("Alle bewerten", type="primary", width="stretch"):
    st.session_state.screen_day = chosen
    st.session_state.pop("screen_errors", None)                  # neu rechnen, was noch fehlt

day = st.session_state.get("screen_day")
if day is None:
    st.info("Stichtag wählen, dann **Alle bewerten** klicken. Beim ersten Mal je Stichtag werden rund 500 "
            "Unternehmen gerechnet und gespeichert; danach ist die Übersicht sofort da.")
    st.stop()

stichtag = as_stichtag(day)
errors = st.session_state.get("screen_errors", {}).get(day)
if errors is None:                                               # nur nach Klick, nicht bei jedem Filtern
    started = datetime.now(timezone.utc)
    bar = st.progress(0.0, text="Bewerte die Mitglieder des S&P 500 …")
    members, errors = screen(db, stichtag, lambda n, count: bar.progress(n / count, text=f"Bewertet: {n} von {count}"))
    bar.empty()
    st.session_state.setdefault("screen_errors", {})[day] = errors
    st.session_state.setdefault("screen_seconds", {})[day] = (datetime.now(timezone.utc) - started).total_seconds()

rows = load_results(db, stichtag)
if not rows and not errors:
    st.warning("Für diesen Stichtag gibt es keine Mitglieder des S&P 500 im Datenbestand.")
    st.stop()

# --------------------------------------------------------------------------- Filter und Kennzahlen

sectors = sorted({r["sector"] for r in rows})
f1, f2 = st.columns(2)
picked = f1.multiselect("Sektor", sectors, placeholder="alle Sektoren")
search = f2.text_input("Suche", placeholder="Name oder Ticker").strip().lower()
shown = [r for r in rows if (not picked or r["sector"] in picked)
         and (not search or search in r["ticker"].lower() or search in r["name"].lower())]
groups = {g: [r for r in shown if r["group"] == g] for g in (UNDER, SLIGHTLY_UNDER, SLIGHTLY_OVER, OVER)}
fair = groups[SLIGHTLY_UNDER] + groups[SLIGHTLY_OVER]

st.subheader(f"Stichtag {day:%d.%m.%Y}")
k = st.columns(5)
k[0].metric("Bewertet", len(shown), border=True)
k[1].metric("Unterbewertet (≥ +20 %)", len(groups[UNDER]), border=True)
k[2].metric("Fair bewertet (±20 %)", len(fair), border=True)
k[3].metric("Überbewertet (≤ −20 %)", len(groups[OVER]), border=True)
k[4].metric("Nicht bewertbar", len(errors), border=True)
if shown:
    median = middle(r["difference_percent"] for r in shown)           # bei gerader Anzahl der Mittelwert der zwei mittleren
    st.caption(f"Mittlere Abweichung (Median): {'+' if median >= 0 else '−'}{de(abs(median) * 100, 1)} %. "
               "Eine Zeile anklicken, um das Unternehmen im Investment-Check zu öffnen."
               + (f" Rechenzeit beim Bewerten: {de(st.session_state.screen_seconds[day], 0)} s."
                  if day in st.session_state.get("screen_seconds", {}) else ""))

# --------------------------------------------------------------------------- Gruppen

t_under, t_fair, t_over, t_none = st.tabs([f"Unterbewertet ({len(groups[UNDER])})", f"Fair bewertet ({len(fair)})",
                                           f"Überbewertet ({len(groups[OVER])})", f"Nicht bewertbar ({len(errors)})"])
with t_under:
    st.caption("Fairer Wert mindestens 20 % über dem Kurs – nach dem Modell deutlich unterbewertet.")
    table(groups[UNDER], "under")
with t_fair:
    st.caption("Fairer Wert höchstens 20 % über oder unter dem Kurs – nach dem Modell ungefähr fair bewertet.")
    st.markdown("**Leicht unterbewertet** (0 bis +20 %)")
    table(groups[SLIGHTLY_UNDER], "slightly_under")
    st.markdown("**Leicht überbewertet** (−20 bis 0 %)")
    table(groups[SLIGHTLY_OVER], "slightly_over")
with t_over:
    st.caption("Fairer Wert mindestens 20 % unter dem Kurs – nach dem Modell deutlich überbewertet.")
    table(groups[OVER], "over")
with t_none:
    st.caption("Hier bricht das Modell bewusst ab, statt eine unsichere Zahl zu zeigen (z. B. Verlust vor Steuern, "
               "fehlende Werte, kein Kurs am Stichtag).")
    if errors:
        st.dataframe(pd.DataFrame(sorted(errors.items()), columns=["Ticker", "Grund"]), hide_index=True,
                     width="stretch")

st.info("Die Einteilung zeigt nur, wie das Modell den Kurs am Stichtag einordnet. Ob sich das danach im Kurs zeigt, "
        "untersucht der systematische Rückblick (README 5.5): Über ein Jahr hatte die Abweichung keine "
        "Vorhersagekraft.")