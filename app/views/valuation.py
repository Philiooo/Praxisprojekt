"""Seite „Bewertung“: DCF als Geschichte in sieben Schritten – vom Cashflow heute zum Wert je Aktie."""

from dataclasses import asdict
from datetime import date, datetime, timezone

import pandas as pd
import streamlit as st

from app.domain.valuation import ValuationError
from app.pipeline.inputs import evaluate, sensitivity
from app.pipeline.run import save_valuation
from app.views import charts
from app.views.charts import MIO, de
from app.views.state import cash_history, company_list, compute, require_database

PERCENT = {"risk_free_rate", "equity_risk_premium", "debt_ratio_stable", "tax_rate", "roc", "reinvestment_rate",
           "g_fundamental", "g_historical", "g_start", "cost_of_equity", "default_spread", "cost_of_debt",
           "equity_weight", "debt_weight", "wacc", "g_stable", "roc_stable", "reinvestment_rate_stable",
           "cost_of_equity_stable", "wacc_stable", "ebit_margin", "roe", "equity_reinvestment_rate",
           "payout_ratio", "roe_stable", "equity_reinvestment_rate_stable"}


def pct(x: float, digits: int = 2) -> str:
    return f"{de(x * 100, digits)} %"


def mrd(x: float, digits: int = 1) -> str:
    return f"{de(x / 1e9, digits)} Mrd. $"


def say(text: str) -> None:
    """Erklärsatz im Info-Kasten. "$" muss maskiert werden, sonst liest Markdown es als Formel (LaTeX)."""
    st.info(text.replace("$", "\\$"))


def help_box(text: str) -> None:
    """Aufklappbarer Kasten unter einem Diagramm."""
    with st.expander("So liest du das Diagramm"):
        st.write(text.replace("$", "\\$"))


def fmt(name: str, value) -> str:
    if value is None:
        return "–"
    if isinstance(value, str):
        return value
    if name in PERCENT:
        return pct(value)
    if abs(value) >= 100_000:
        return f"{de(value / MIO)} Mio."
    return de(value, 2)


# --------------------------------------------------------------------------- Eingaben

st.title("DCF-Bewertung nach Damodaran")
db = require_database()
companies = {c["ticker"]: c for c in company_list()}
with st.sidebar:
    ticker = st.selectbox("Unternehmen", list(companies),
                          format_func=lambda t: f"{t} – {companies[t].get('name') or ''}",
                          index=list(companies).index("AAPL") if "AAPL" in companies else 0)
    day = st.date_input("Stichtag", value=date(2024, 10, 16), format="DD.MM.YYYY")
    with st.expander("Annahmen anpassen"):
        use_beta = st.checkbox("Beta vorgeben")
        beta = st.number_input("Beta", value=1.0, step=0.01, format="%.3f", disabled=not use_beta)
        use_ratio = st.checkbox("FK-Quote der stabilen Phase vorgeben")
        ratio = st.number_input("FK-Quote (%)", value=10.0, step=0.1, disabled=not use_ratio)
    save = st.checkbox("Ergebnis speichern", value=True)
    if st.button("Bewerten", type="primary", width="stretch"):
        # Auftrag merken: Bei jeder späteren Eingabe (Regler, Umschalter) läuft das Skript neu,
        # die Bewertung soll dann aber stehen bleiben.
        st.session_state.request = dict(ticker=ticker, day=day, beta=beta if use_beta else None,
                                        ratio=ratio / 100 if use_ratio else None, save=save, saved=False)

request = st.session_state.get("request")
if request is None:
    st.info("Unternehmen und Stichtag wählen, dann **Bewerten** klicken.")
    st.stop()

try:
    with st.spinner("Rechne …"):
        collected, v = compute(request["ticker"], request["day"], request["beta"], request["ratio"])
except ValuationError as exc:
    st.error(f"Bewertung nicht möglich: {exc}")
    st.stop()

if request["save"] and not request["saved"]:      # nur einmal je Klick speichern, nicht bei jedem Neuladen
    stichtag = datetime(request["day"].year, request["day"].month, request["day"].day, tzinfo=timezone.utc)
    request["run_id"] = save_valuation(db, stichtag, collected, v, datetime.now(timezone.utc))
    request["saved"] = True

x, c, src = collected.inputs, v.computed, collected.sources
company = companies.get(v.ticker, {})
fcff = v.path == "FCFF"
discount = c["wacc"] if fcff else c["cost_of_equity"]
discount_name = "WACC" if fcff else "Eigenkapitalkosten"
plotly_config = {"displaylogo": False}
start_year = request["day"].year          # Jahr 1 der Projektion = Stichtagsjahr + 1
grid = sensitivity(collected, v)          # 5 × 5 Tabelle: wird für Szenarien (2) und Sensitivität (7) gebraucht

# --------------------------------------------------------------------------- Kopfbereich

left, right = st.columns([3, 1])
left.subheader(f"{company.get('name') or v.ticker} ({v.ticker}) zum {request['day']:%d.%m.%Y}")
left.caption(f"{company.get('sector') or 'Sektor unbekannt'} · Typ {v.company_type} · {v.path}-Pfad · "
             f"Basisjahr {src.get('base_period')} · {src.get('price')}")
right.badge(v.investment_signal, color="green" if v.difference_percent >= 0 else "red")
for note in v.notes:
    st.caption(f"Hinweis: {note}")
if request.get("run_id"):
    st.caption(f"Gespeichert, run_id {request['run_id']}")

# --------------------------------------------------------------------------- 1 Auf einen Blick

with st.container(border=True):
    st.subheader("1 · Auf einen Blick")
    st.caption("Wie weit liegt der berechnete Wert über oder unter dem Börsenkurs? Grenzen ±20 % nach WI Tab. 6.3.")
    if v.intrinsic_value <= 0:
        st.warning("Der faire Wert ist nicht positiv – ein Vergleich mit dem Kurs ist nicht sinnvoll.")
    else:
        deviation = v.difference_percent              # (fairer Wert − Kurs) ÷ Kurs, überall in der App gleich
        gauge_col, metric_col = st.columns([6, 5])
        gauge_col.plotly_chart(charts.gauge(v), width="stretch", config=plotly_config)
        with metric_col:
            m1, m2 = st.columns(2)
            m1.metric("Fairer Wert je Aktie", f"{de(v.intrinsic_value, 2)} $", border=True,
                      help="Wert des Eigenkapitals geteilt durch die verwässerte Aktienanzahl.")
            m2.metric("Kurs am Stichtag", f"{de(v.market_price, 2)} $", border=True)
            m3, m4 = st.columns(2)
            m3.metric("Abweichung", charts.signed(deviation), border=True,
                      delta="unterbewertet" if deviation >= 0 else "überbewertet",
                      delta_color="normal" if deviation >= 0 else "inverse",
                      help="(fairer Wert − Kurs) ÷ Kurs. Positiv = Aktie ist nach dem Modell mehr wert, als sie kostet.")
            m4.metric(discount_name, pct(discount), border=True, delta=f"Beta {de(x.beta, 2)}", delta_color="off",
                      help="Damit werden die künftigen Cashflows auf heute abgezinst.")
        say(f"Der faire Wert liegt **{de(abs(deviation) * 100, 1)} % {'über' if deviation >= 0 else 'unter'}** dem "
            f"Kurs – Einstufung nach WI Tab. 6.3: **{v.investment_signal}**.")

# --------------------------------------------------------------------------- 2 Szenarien

with st.container(border=True):
    st.subheader("2 · Wohin kann es gehen?")
    st.caption("Fairer Wert, wenn eine Annahme etwas anders ist – vom heutigen Kurs aus gesehen.")
    rows = charts.scenario_rows(grid, discount_name)
    st.plotly_chart(charts.scenarios(rows, v.market_price), width="stretch", config=plotly_config)
    up = [r for r in rows if r[1] > v.market_price]
    best = max(rows, key=lambda r: r[1])
    say(f"In **{len(up)} von {len(rows)}** Fällen liegt der faire Wert über dem Kurs. "
        f"Am höchsten ist er bei „{best[0]}“: **{de(best[1], 2)} $**.")
    help_box("Die gelbe Linie ist der Kurs heute. Jede Zeile ist eine veränderte Annahme, der Punkt der faire Wert in "
             "diesem Fall. Grüner Strich: Die Aktie wäre günstig, roter Strich: teuer. Das Modell rechnet die Werte für "
             "jedes Unternehmen automatisch neu – es ist keine Kursprognose.")

# --------------------------------------------------------------------------- 3 Cashflow heute

with st.container(border=True):
    st.subheader("3 · Wie viel freies Geld erwirtschaftet das Unternehmen heute?")
    st.caption(("Vom Umsatz zum Free Cashflow to Firm (FCFF) in den letzten 12 Monaten." if fcff else
                "Vom Jahresüberschuss zum Free Cashflow to Equity (FCFE) in den letzten 12 Monaten.")
               + " Rote Balken ziehen vom vorherigen Stand ab, grüne kommen dazu, blaue sind Zwischenstände.")
    steps = charts.base_year_steps(v, x)
    chart_col, detail_col = st.columns([3, 2])
    chart_col.plotly_chart(charts.base_year_waterfall(steps), width="stretch", config=plotly_config)
    with detail_col:
        chosen = st.selectbox("Position erklären", [s["name"] for s in steps], index=len(steps) - 1)
        s = next(s for s in steps if s["name"] == chosen)
        st.metric(s["name"], f"{de(abs(s['value']) / MIO)} Mio. $")
        st.write(s["text"])
    if fcff:
        reinvest = (f"Weil zuletzt weniger investiert als abgeschrieben wurde, kommen noch {mrd(-c['reinvestment'])} hinzu"
                    if c["reinvestment"] < 0 else f"Davon werden {mrd(c['reinvestment'])} wieder investiert")
        say(f"Von **{mrd(x.revenue)}** Umsatz bleiben nach Kosten und Steuern **{mrd(c['after_tax_ebit'])}**. "
            f"{reinvest}: Frei verfügbar sind **{mrd(c['fcff'])}**.")
    else:
        say(f"Vom Jahresüberschuss von **{mrd(x.net_income)}** fließen **{mrd(c['fcfe'])}** als Dividenden und "
            f"Aktienrückkäufe an die Aktionäre. Der Rest ({mrd(c['equity_reinvestment'])}) bleibt im Unternehmen.")

# --------------------------------------------------------------------------- 4 Nächste 10 Jahre

with st.container(border=True):
    st.subheader("4 · Wie entwickelt sich der Cashflow?")
    st.caption("Links echte Werte je Quartal (jeweils die letzten 12 Monate), rechts die Annahme des Modells ab dem "
               "Stichtag. Wachstum und Reinvestitionsquote laufen linear auf die Werte der stabilen Phase zu "
               "(WI Formel 5.1).")
    base_label = "Umsatz" if fcff else "Jahresüberschuss"
    only_projection = f"Nur Projektion ({base_label})"
    show = st.segmented_control("Anzeigen", ["Verlauf & Annahme", only_projection], default="Verlauf & Annahme")
    history = cash_history(v.ticker, request["day"], v.path)
    if show != only_projection:
        st.plotly_chart(charts.cashflow_history_chart(history, v, request["day"]), width="stretch",
                        config=plotly_config)
    else:
        st.plotly_chart(charts.projection_chart(v, "base", start_year), width="stretch", config=plotly_config)
    first, last = v.projection[0], v.projection[-1]
    if len(history) >= 4:
        past = [h["value"] for h in history]
        years_back = request["day"].year - history[0]["period_end"].year
        say(f"In den letzten **{years_back} Jahren** lag der {v.path} zwischen **{mrd(min(past))}** und "
            f"**{mrd(max(past))}**. Das Modell nimmt für {start_year + 10} **{mrd(last.cash_flow)}** an – "
            f"nur mit dem Dauerwachstum von {pct(c['g_stable'])} wären es "
            f"{mrd(c['fcff' if fcff else 'fcfe'] * (1 + c['g_stable']) ** 10)}.")
    growth = (f"Das Wachstum bleibt bei **{pct(c['g_stable'])}**" if abs(c["g_start"] - c["g_stable"]) < 1e-6
              else f"Das Wachstum läuft von **{pct(c['g_start'])}** auf **{pct(c['g_stable'])}**")
    say(f"{growth}, die Reinvestitionsquote "
        f"von **{pct(first.reinvestment_rate, 1)}** auf **{pct(last.reinvestment_rate, 1)}**. Der freie Cashflow "
        f"geht dadurch von **{mrd(first.cash_flow)}** ({start_year + 1}) auf **{mrd(last.cash_flow)}** "
        f"({start_year + 10}).")

# --------------------------------------------------------------------------- 5 Abzinsen

with st.container(border=True):
    st.subheader("5 · Was ist Geld aus der Zukunft heute wert?")
    st.caption(f"Jeder Cashflow wird mit dem {discount_name} auf heute abgezinst. Regler verschieben – "
               "die Bewertung wird komplett neu gerechnet.")
    base_rate = round(discount * 100, 1)
    chosen_rate = st.slider(f"{discount_name} in %", min_value=base_rate - 3, max_value=base_rate + 3,
                            value=base_rate, step=0.1, format="%.1f")
    try:
        shift = 0.0 if chosen_rate == base_rate else chosen_rate / 100 - discount   # unverändert = exakt Basisfall
        scenario = evaluate(collected, wacc_shift=shift)
        st.plotly_chart(charts.discount_chart(scenario, start_year), width="stretch", config=plotly_config)
        factor = 1 / (1 + chosen_rate / 100) ** 10
        say(f"Ein Dollar in 10 Jahren ist heute bei **{de(chosen_rate, 1)} %** nur **{de(factor, 2)} $** wert. "
            f"Die zehn Jahre zusammen sind heute **{mrd(scenario.bridge['pv_cash_flows'], 0)}** wert, "
            f"der faire Wert läge bei **{de(scenario.intrinsic_value, 2)} $** je Aktie.")
    except ValuationError as exc:
        st.warning(f"Bei {de(chosen_rate, 1)} % nicht rechenbar: {exc}")

# --------------------------------------------------------------------------- 6 Woraus besteht der Wert

with st.container(border=True):
    st.subheader("6 · Woraus besteht der Wert – und wem gehört er?")
    st.caption("Von links nach rechts wie ein Geldfluss. Die Breite jedes Bands ist der Betrag – "
               "mit der Maus darüberfahren zeigt den genauen Wert.")
    b, t = v.bridge, v.terminal
    st.plotly_chart(charts.value_sankey(v, x, start_year), width="stretch", config=plotly_config)
    owners = (f"Nach Abzug von {mrd(b['debt'], 0)} Schulden gehören den Aktionären **{mrd(b['equity_value'], 0)}**"
              if fcff else f"Den Aktionären gehören **{mrd(b['equity_value'], 0)}**")
    say(f"**{pct(t['share_of_value'], 0)}** des Werts kommen aus der Zeit nach {start_year + 10} (Terminal Value). "
        f"{owners} – geteilt durch {de(b['diluted_shares'] / 1e9, 2)} Mrd. Aktien sind das "
        f"**{de(v.intrinsic_value, 2)} $ je Aktie**.")
    help_box("Ganz links steht, woher der Wert genau kommt: jedes der 10 Jahre einzeln (abgezinst auf heute), der "
             "Terminal Value aufgeteilt in „gleichbleibender Cashflow für immer“ und „Zusatzwert durch das "
             "Dauerwachstum“, und die Kasse aufgeteilt nach Bargeld und Wertpapieren. Rechts steht, wem der Wert "
             "gehört: zuerst den Gläubigern (Schulden), der Rest den Aktionären.")

# --------------------------------------------------------------------------- 7 Sensitivität

with st.container(border=True):
    st.subheader("7 · Wie sicher ist diese Zahl?")
    st.caption("Oben: Welche Annahme bewegt den Wert am stärksten? Unten: alle Kombinationen aus "
               f"{discount_name} und Dauerwachstum (WI Tab. 9.1).")
    t_rows = charts.tornado_rows(grid, v, discount_name)
    st.plotly_chart(charts.tornado(t_rows, v), width="stretch", config=plotly_config)
    st.plotly_chart(charts.sensitivity_heatmap(grid, v.market_price, x.risk_free_rate), width="stretch",
                    config=plotly_config)
    allowed = [not bad for bad in charts.above_risk_free(grid, x.risk_free_rate)]   # Regel 3.18: g ≤ Zins
    cells = [val for row in grid["values"] for val, ok in zip(row, allowed) if val is not None and ok]
    above = sum(val > v.market_price for val in cells)
    top = t_rows[-1]
    verdict = (f"**{above} von {len(cells)}** Kombinationen liegen über dem Kurs." if above else
               f"**Keine** Kombination erreicht den Kurs von {de(v.market_price, 2)} $ – das Ergebnis ist robust.")
    say(f"Am stärksten wirkt **{top[0]}**: Der Wert schwankt dann zwischen **{de(top[2], 2)} $** und "
        f"**{de(top[1], 2)} $**. {verdict}")
    help_box("Oben wird immer nur eine Annahme verändert. Ein langer Balken bedeutet: Diese Annahme ist sehr wichtig "
             "und sollte besonders sorgfältig geprüft werden. Unten: Weiß umrandet ist der Basisfall, grün umrandet "
             "sind Kombinationen, bei denen der faire Wert über dem Kurs liegt. Abgedunkelte Spalten haben ein "
             "Dauerwachstum über dem risikolosen Zins – das schließt das Modell aus (WI 3.18); sie stehen nur zur "
             "Information da und zählen im Satz oben nicht mit.")

# --------------------------------------------------------------------------- Alle Zahlen

with st.expander("Alle Zahlen anzeigen (Rohdaten, Kennzahlen, Quellen)"):
    tab1, tab2, tab3 = st.tabs(["Rohdaten", "Kennzahlen", "Projektion"])
    rows = [(k, fmt(k, val)) for k, val in asdict(x).items() if k not in ("ticker", "sector")]
    tab1.dataframe(pd.DataFrame(rows, columns=["Größe", "Wert"]), hide_index=True, width="stretch")
    tab1.dataframe(pd.DataFrame(src.items(), columns=["Größe", "Quelle"]), hide_index=True, width="stretch")
    tab2.dataframe(pd.DataFrame([(k, fmt(k, val)) for k, val in c.items()], columns=["Größe", "Wert"]),
                   hide_index=True, width="stretch")
    tab3.dataframe(pd.DataFrame([asdict(p) for p in v.projection]), hide_index=True, width="stretch")