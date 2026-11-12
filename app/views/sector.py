"""Seite „Branche“: das bewertete Unternehmen im Vergleich mit allen S&P-500-Mitgliedern seines Sektors."""

import statistics
from datetime import date

import pandas as pd
import streamlit as st

from app.domain.valuation import classify
from app.pipeline.history import peer_metrics
from app.views import charts
from app.views.charts import de
from app.views.state import as_stichtag, company_list, database, require_database


def say(text: str) -> None:
    st.info(text.replace("$", "\\$"))


def pct(x: float | None, digits: int = 1) -> str:
    return "–" if x is None else f"{de(x * 100, digits)} %"


@st.cache_data(ttl=3600, show_spinner=False)
def peers_of(sector: str, day: date) -> list[dict]:
    """Kennzahlen aller Peers – zwischengespeichert, weil dafür jedes Unternehmen einzeln geladen wird."""
    return peer_metrics(database(), sector, as_stichtag(day))


require_database()
st.title("Branche")
request = st.session_state.get("request")
if request is None:
    st.info("Zuerst auf der Seite **Bewertung** ein Unternehmen und einen Stichtag wählen und **Bewerten** klicken.")
    st.stop()

companies = {c["ticker"]: c for c in company_list()}
focus, day = request["ticker"], request["day"]
sector = companies.get(focus, {}).get("sector")
if not sector:
    st.warning(f"Für {focus} ist kein Sektor hinterlegt – kein Branchenvergleich möglich.")
    st.stop()
financial = classify(sector, None, None, None) == "Financial"
labels = (("Eigenkapitalrendite (ROE)", "Ausschüttungsquote") if financial else
          ("EBIT-Marge", "FCFF in % vom Umsatz"))
st.subheader(f"{sector} · Stichtag {day:%d.%m.%Y}")
st.caption("Alle Unternehmen des Sektors, die am Stichtag im S&P 500 waren – Kennzahlen der letzten 12 Monate, "
           "gleiche Formeln wie in der Bewertung.")

with st.spinner("Lade alle Unternehmen der Branche …"):
    peers = peers_of(sector, day)
shown = [p for p in peers if p["x"] is not None and p["y"] is not None]
if len(shown) < 5:
    st.warning("Zu wenige Vergleichsunternehmen mit vollständigen Daten.")
    st.stop()


def median(key: str) -> float | None:
    values = [p[key] for p in shown if p.get(key) is not None]
    return statistics.median(values) if values else None


medians = {key: median(key) for key in ("x", "y", "roc", "growth", "debt_ratio")}
m1, m2, m3, m4 = st.columns(4)
m1.metric("Unternehmen", len(shown), border=True)
m2.metric(f"Median {labels[0]}", pct(medians["x"]), border=True)
m3.metric(f"Median {labels[1]}", pct(medians["y"]), border=True)
m4.metric("Median Wachstum", pct(medians["growth"]), border=True,
          help="Umsatzwachstum (bei Finanzwerten: Gewinnwachstum) gegenüber dem Vorjahr")

# --------------------------------------------------------------------------- H: Punktwolke

with st.container(border=True):
    st.subheader(f"Wo steht {focus} unter den {sector}-Werten?")
    st.caption(f"Rechts = höhere {labels[0]}, oben = höhere {labels[1]}. Gestrichelt: das typische Unternehmen "
               "(Median). Klick auf einen Punkt zeigt, wie man dessen Bewertung öffnet.")
    others = sorted(p["ticker"] for p in shown if p["ticker"] != focus)
    highlight = st.multiselect("Zusätzlich hervorheben", others, max_selections=4, placeholder="z. B. MSFT, NVDA")
    event = st.plotly_chart(charts.peer_scatter(shown, focus, highlight, labels), width="stretch",
                            config={"displaylogo": False}, on_select="rerun", selection_mode="points",
                            key=f"peers_{sector}_{day}")
    me = next((p for p in shown if p["ticker"] == focus), None)
    if me:
        better = [labels[i] for i, key in enumerate(("x", "y")) if me[key] > medians[key]]
        verdict = ("in **beiden** Kennzahlen über dem Median" if len(better) == 2 else
                   f"nur bei **{better[0]}** über dem Median" if better else "in **beiden** Kennzahlen unter dem Median")
        rank = sorted(shown, key=lambda p: p["y"], reverse=True).index(me) + 1
        say(f"{focus} liegt {verdict}: {labels[0]} {pct(me['x'])} (Median {pct(medians['x'])}), {labels[1]} "
            f"{pct(me['y'])} (Median {pct(medians['y'])}). Bei {labels[1]} ist das Platz **{rank} von {len(shown)}**.")
    else:
        st.caption(f"{focus} hat am Stichtag keine vollständigen Daten für den Vergleich.")
    clicked = next((p.get("customdata") for p in (event.selection.points if event and event.selection else [])), None)
    if isinstance(clicked, list):
        clicked = clicked[0] if clicked else None
    if clicked and clicked != focus:
        if st.button(f"Bewertung von {clicked} zum {day:%d.%m.%Y} öffnen →"):
            st.session_state.request = dict(ticker=clicked, day=day, beta=None, ratio=None, save=False, saved=True)
            st.switch_page("views/valuation.py")
    with st.expander("So liest du das Diagramm"):
        st.write(f"Jeder Punkt ist ein Unternehmen. Je weiter rechts, desto mehr bleibt von 100 Einheiten "
                 f"{'Eigenkapital als Gewinn' if financial else 'Umsatz als operativer Gewinn'}; je weiter oben, desto "
                 f"mehr {'wird ausgeschüttet' if financial else 'bleibt als freies Geld'}. Es geht um Effizienz, nicht "
                 "um Größe. Die Achsen zeigen die mittleren 90 % der Unternehmen – einzelne Ausreißer liegen außerhalb.")

# --------------------------------------------------------------------------- Vergleichstabelle

with st.container(border=True):
    st.subheader("Platz in der Branche")
    st.caption("Jede Kennzahl auf derselben Skala: Wie viel Prozent der Branche sind schlechter? Rechts = besser, "
               "Mitte = Median. Bei der FK-Quote ist weniger besser. Darunter die genauen Werte "
               "(grün = besser als der Median, rot = schlechter).")
    rows = [("x", labels[0], True), ("y", labels[1], True), ("growth", "Wachstum", True)]
    if not financial:
        rows += [("roc", "Kapitalrendite (ROC)", True), ("debt_ratio", "Fremdkapitalquote", False)]
    columns = [focus] + [t for t in highlight if t != focus]
    by_ticker = {p["ticker"]: p for p in shown}
    table = {"Kennzahl": [r[1] for r in rows], "Median": [pct(medians[r[0]]) for r in rows]}
    colors = {"Kennzahl": [""] * len(rows), "Median": [""] * len(rows)}
    for ticker in columns:
        p = by_ticker.get(ticker, {})
        table[ticker] = [pct(p.get(key)) for key, _, _ in rows]
        colors[ticker] = [
            "" if p.get(key) is None or medians[key] is None else
            f"color: {charts.COLORS['plus'] if (p[key] > medians[key]) == high_is_good else charts.COLORS['minus']}"
            for key, _, high_is_good in rows]
    st.plotly_chart(charts.peer_position(shown, columns, rows), width="stretch", config={"displaylogo": False})
    frame = pd.DataFrame(table)[["Kennzahl"] + columns + ["Median"]]
    style = pd.DataFrame(colors)[frame.columns]
    st.dataframe(frame.style.apply(lambda _: style, axis=None), hide_index=True, width="stretch")
    with st.expander(f"Alle {len(shown)} Unternehmen"):
        full = pd.DataFrame([{"Ticker": p["ticker"], "Name": p["name"], labels[0]: p["x"] * 100,
                              labels[1]: p["y"] * 100,
                              "Wachstum": None if p["growth"] is None else p["growth"] * 100} for p in shown])
        st.dataframe(full.sort_values(labels[1], ascending=False), hide_index=True, width="stretch",
                     column_config={k: st.column_config.NumberColumn(k, format="%.1f %%")
                                    for k in (labels[0], labels[1], "Wachstum")})