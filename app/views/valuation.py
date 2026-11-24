"""Seite „Herleitung“: Wie entsteht der faire Wert, wie sicher ist er und hat das Modell früher gestimmt?

Unternehmen und Stichtag werden auf der Seite „Investment-Check“ gewählt (session_state.request)."""

from dataclasses import asdict
from datetime import datetime, timedelta, timezone

import pandas as pd
import streamlit as st

from app.domain.valuation import ValuationError
from app.pipeline.history import backtest, load_history, price_series
from app.pipeline.inputs import MARKET_INDEX, evaluate, sensitivity
from app.views import charts
from app.views.charts import MIO, de
from app.views.state import cash_history, company_list, compute, require_database

PERCENT = {"risk_free_rate", "equity_risk_premium", "debt_ratio_stable", "tax_rate", "roc", "reinvestment_rate",
           "g_fundamental", "g_historical", "g_start", "cost_of_equity", "default_spread", "cost_of_debt",
           "equity_weight", "debt_weight", "wacc", "g_stable", "roc_stable", "reinvestment_rate_stable",
           "cost_of_equity_stable", "wacc_stable", "ebit_margin", "roe", "equity_reinvestment_rate",
           "payout_ratio", "roe_stable", "equity_reinvestment_rate_stable", "roc_base", "reinvestment_rate_base",
           "tax_rate_stable", "marginal_tax_rate", "rd_margin", "roe_base", "equity_reinvestment_rate_base"}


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


# --------------------------------------------------------------------------- Auftrag von der Startseite

st.title("Wie entsteht der faire Wert?")
db = require_database()
companies = {c["ticker"]: c for c in company_list()}
request = st.session_state.get("request")
if request is None:
    st.info("Zuerst auf der Seite **Investment-Check** ein Unternehmen und einen Stichtag wählen und "
            "**Bewerten** klicken.")
    st.stop()

try:
    with st.spinner("Rechne …"):
        collected, v = compute(request["ticker"], request["day"], request["beta"], request["ratio"])
except ValuationError as exc:
    st.error(f"Bewertung nicht möglich: {exc}")
    st.stop()

x, c, src = collected.inputs, v.computed, collected.sources
company = companies.get(v.ticker, {})
fcff = v.path == "FCFF"
discount = c["wacc"] if fcff else c["cost_of_equity"]
discount_name = "WACC" if fcff else "Eigenkapitalkosten"
plotly_config = {"displaylogo": False}
start_year = request["day"].year          # Jahr 1 der Projektion = Stichtagsjahr + 1
grid = sensitivity(collected, v)          # 5 × 5 Tabelle für die Sensitivität (4)
t_rows = charts.tornado_rows(grid, v, discount_name)

# --------------------------------------------------------------------------- Kopfbereich

st.subheader(f"{company.get('name') or v.ticker} ({v.ticker}) zum {request['day']:%d.%m.%Y}")
st.caption(f"{company.get('sector') or 'Sektor unbekannt'} · Typ {v.company_type} · {v.path}-Pfad · "
           f"Basisjahr {src.get('base_period')} · {src.get('price')}")
m1, m2, m3, m4 = st.columns(4)
m1.metric("Fairer Wert je Aktie", f"{de(v.intrinsic_value, 2)} $", border=True,
          help="Wert des Eigenkapitals geteilt durch die verwässerte Aktienanzahl.")
m2.metric("Kurs am Stichtag", f"{de(v.market_price, 2)} $", border=True)
m3.metric("Abweichung", charts.signed(v.difference_percent), border=True,
          delta="unterbewertet" if v.difference_percent >= 0 else "überbewertet",
          delta_color="normal" if v.difference_percent >= 0 else "inverse", delta_arrow="off",
          help="(fairer Wert − Kurs) ÷ Kurs. Positiv = Aktie ist nach dem Modell mehr wert, als sie kostet.")
m4.metric(discount_name, pct(discount), border=True, delta=f"Beta {de(x.beta, 2)}", delta_color="off",
          delta_arrow="off", help="Damit werden die künftigen Cashflows auf heute abgezinst.")
for note in v.notes:
    st.caption(f"Hinweis: {note}")

# --------------------------------------------------------------------------- 1 Cashflow heute

with st.container(border=True):
    st.subheader("1 · Wie viel freies Geld erwirtschaftet das Unternehmen heute?")
    st.caption(("Vom Umsatz zum Free Cashflow to Firm (FCFF) in den letzten 12 Monaten." if fcff else
                "Vom Jahresüberschuss zum Free Cashflow to Equity (FCFE) in den letzten 12 Monaten.")
               + " Rote Balken ziehen ab, grüne kommen dazu, blaue sind Zwischenstände. Mit der Maus auf einen "
               "Balken zeigt, was dahintersteckt.")
    steps = charts.base_year_steps(v, x)
    st.plotly_chart(charts.base_year_waterfall(steps), width="stretch", config=plotly_config)
    if fcff:
        reinvest = (f"Weil zuletzt weniger investiert als abgeschrieben wurde, kommen noch {mrd(-c['reinvestment'])} hinzu"
                    if c["reinvestment"] < 0 else f"Davon werden {mrd(c['reinvestment'])} wieder investiert")
        say(f"Von **{mrd(x.revenue)}** Umsatz bleiben nach Kosten und Steuern **{mrd(c['after_tax_ebit'])}**. "
            f"{reinvest}: Frei verfügbar sind **{mrd(c['fcff'])}**.")
        if c["rd_net"]:
            st.caption(f"Für Wachstum und Kapitalrendite zählt Forschung und Entwicklung zusätzlich als Investition "
                       f"({mrd(c['rd_net'])} netto). Der FCFF ändert sich dadurch nicht – Details im Rechenweg, "
                       "Abschnitt 3.".replace("$", "\\$"))
    else:
        say(f"Vom Jahresüberschuss von **{mrd(x.net_income)}** fließen **{mrd(c['fcfe'])}** als Dividenden und "
            f"Aktienrückkäufe an die Aktionäre. Der Rest ({mrd(c['equity_reinvestment'])}) bleibt im Unternehmen.")

# --------------------------------------------------------------------------- 2 Nächste 10 Jahre

with st.container(border=True):
    st.subheader("2 · Wie entwickelt sich der Cashflow?")
    st.caption("Links echte Werte je Quartal (jeweils die letzten 12 Monate), rechts die Annahme des Modells ab dem "
               "Stichtag. Wachstum und Reinvestitionsquote laufen linear auf die Werte der stabilen Phase zu "
               "(WI Formel 5.1).")
    history = cash_history(v.ticker, request["day"], v.path)
    st.plotly_chart(charts.cashflow_history_chart(history, v, request["day"]), width="stretch", config=plotly_config)
    first, last = v.projection[0], v.projection[-1]
    if len(history) >= 4:
        past = [h["value"] for h in history]
        years_back = request["day"].year - history[0]["period_end"].year
        steady = c["fcff" if fcff else "fcfe"] * (1 + c["g_stable"]) ** 10
        compare = ("Das Modell liegt darunter, weil es mit mehr Reinvestition" + (" und höheren Steuern" if fcff else "")
                   + " rechnet." if last.cash_flow < steady else
                   "Das Modell liegt darüber, weil es in den ersten Jahren mit mehr Wachstum rechnet.")
        say(f"In den letzten **{years_back} Jahren** lag der {v.path} zwischen **{mrd(min(past))}** und "
            f"**{mrd(max(past))}**. Das Modell nimmt für {start_year + 10} **{mrd(last.cash_flow)}** an. "
            f"Die gepunktete Linie schreibt den heutigen Cashflow nur mit {pct(c['g_stable'])} fort, ohne dass sich "
            f"sonst etwas ändert ({mrd(steady)}). {compare}")
    growth = (f"Das Wachstum bleibt bei **{pct(c['g_stable'])}**" if abs(c["g_start"] - c["g_stable"]) < 1e-6
              else f"Das Wachstum läuft von **{pct(c['g_start'])}** auf **{pct(c['g_stable'])}**")
    say(f"{growth}, die Reinvestitionsquote "
        f"von **{pct(first.reinvestment_rate, 1)}** auf **{pct(last.reinvestment_rate, 1)}**. Der freie Cashflow "
        f"geht dadurch von **{mrd(first.cash_flow)}** ({start_year + 1}) auf **{mrd(last.cash_flow)}** "
        f"({start_year + 10}).")

# --------------------------------------------------------------------------- 3 Vom Cashflow zum Wert je Aktie

with st.container(border=True):
    st.subheader("3 · Vom Cashflow zum Wert je Aktie")
    st.caption(f"Alle künftigen Cashflows werden mit {pct(discount)} {discount_name} auf heute abgezinst und "
               "addiert (Barwert). Was danach den Aktionären gehört, wird durch die Zahl der Aktien geteilt. "
               "Beträge in Mrd. $.")
    b, t = v.bridge, v.terminal
    steps = [("Jahre 1–10", b["pv_cash_flows"]), (f"nach {start_year + 10}", b["pv_terminal"])]
    if fcff:
        steps += [("+ Kasse", b["non_operating_assets"]), ("− Schulden", b["debt"])]
    steps += [("= Eigenkapital", b["equity_value"])]
    for column, (label, amount) in zip(st.columns(len(steps)), steps):
        column.metric(label, de(amount / 1e9), border=True)
    say(f"**{pct(t['share_of_value'], 0)}** des Werts kommen aus der Zeit nach {start_year + 10} (Terminal Value) – "
        "deshalb entscheiden Dauerwachstum und Kapitalkosten der stabilen Phase am meisten. Geteilt durch "
        f"{de(b['diluted_shares'] / 1e9, 2)} Mrd. Aktien ergibt das **{de(v.intrinsic_value, 2)} $ je Aktie**.")
    with st.expander("Was heißt abzinsen?"):
        st.write(f"Ein Dollar in zehn Jahren ist heute weniger wert, weil man das Geld heute anlegen könnte. Bei "
                 f"{pct(discount)} sind 100 \\$ im Jahr {start_year + 10} heute nur "
                 f"{de(100 / (1 + discount) ** 10)} \\$ wert. Jede einzelne Rechnung steht auf der Seite **Rechenweg**.")

# --------------------------------------------------------------------------- 4 Sensitivität

with st.container(border=True):
    st.subheader("4 · Wie sicher ist diese Zahl?")
    st.caption("Welche Annahme bewegt den fairen Wert am stärksten? Jeder Balken ändert genau eine Annahme.")
    st.plotly_chart(charts.tornado(t_rows, v), width="stretch", config=plotly_config)
    allowed = [not bad for bad in charts.above_risk_free(grid, x.risk_free_rate)]   # Regel 3.18: g ≤ Zins
    cells = [val for row in grid["values"] for val, ok in zip(row, allowed) if val is not None and ok]
    above = sum(val > v.market_price for val in cells)
    top = t_rows[-1]
    verdict = (f"Von {len(cells)} Kombinationen aus {discount_name} und Dauerwachstum (WI Tab. 9.1) liegen "
               f"**{above}** über dem Kurs." if above else
               f"**Keine** von {len(cells)} Kombinationen aus {discount_name} und Dauerwachstum (WI Tab. 9.1) "
               f"erreicht den Kurs von {de(v.market_price, 2)} $ – das Urteil ist robust.")
    say(f"Am stärksten wirkt **{top[0]}**: Der Wert schwankt dann zwischen **{de(top[2], 2)} $** und "
        f"**{de(top[1], 2)} $**. {verdict}")
    help_box("Ein langer Balken bedeutet: Diese Annahme ist sehr wichtig und sollte besonders sorgfältig geprüft "
             "werden. Für den Satz oben zählen nur Kombinationen, bei denen das Dauerwachstum nicht über dem "
             "risikolosen Zins liegt – mehr lässt das Modell nicht zu (WI 3.18).")
    st.markdown(f"**Selbst ausprobieren:** {discount_name} frei wählen – die Bewertung wird komplett neu gerechnet.")
    base_rate = round(discount * 100, 1)
    slider_col, result_col = st.columns([3, 1])
    chosen_rate = slider_col.slider(f"{discount_name} in %", min_value=base_rate - 3, max_value=base_rate + 3,
                                    value=base_rate, step=0.1, format="%.1f")
    try:
        shift = 0.0 if chosen_rate == base_rate else chosen_rate / 100 - discount   # unverändert = exakt Basisfall
        scenario = evaluate(collected, wacc_shift=shift)
        result_col.metric("Fairer Wert", f"{de(scenario.intrinsic_value, 2)} $", border=True,
                          delta=charts.signed(scenario.intrinsic_value / v.intrinsic_value - 1) + " ggü. Basis",
                          delta_color="off", delta_arrow="off")
    except ValuationError as exc:
        result_col.warning(f"Bei {de(chosen_rate, 1)} % nicht rechenbar: {exc}")

# --------------------------------------------------------------------------- 5 Rückblick

with st.container(border=True):
    st.subheader("5 · Hat das Modell früher gestimmt?")
    st.caption("Jeder Punkt ist eine frühere Quartalsbewertung: was das Modell damals sagte (links/rechts) und ob die "
               "Aktie im Jahr danach besser oder schlechter lief als der S&P 500 (oben/unten).")
    history = load_history(db, v.ticker)
    now = datetime.now(timezone.utc)
    prices = price_series(db, v.ticker, history[0]["date"], now) if history else []
    market = price_series(db, MARKET_INDEX, history[0]["date"] - timedelta(days=10), now) if history else []
    points = backtest(history, prices, market)
    if len(points) < 4:
        st.caption("Dafür liegen zu wenige Quartalsbewertungen vor. Der Verlauf wird beim Bewerten auf der Seite "
                   "**Investment-Check** berechnet; Stichtage, an denen das Modell abbricht, fehlen.")
    else:
        st.plotly_chart(charts.backtest_chart(points), width="stretch", config=plotly_config)
        beat = sum(p["excess"] > 0 for p in points)
        right = sum((p["model"] > 0) == (p["excess"] > 0) for p in points)
        say(f"Die Aktie lief nach **{beat} von {len(points)}** Stichtagen besser als der S&P 500. Die Richtung des "
            f"Modells (günstig → besser als der Markt, teuer → schlechter) traf in **{right} von {len(points)}** "
            "Fällen zu.")
        st.caption("Zum Vergleich: Über alle S&P-500-Unternehmen der Jahre 2015 bis 2024 (4.439 Bewertungen, "
                   "README 5.5) zeigt die Abweichung zwischen fairem Wert und Kurs keine Vorhersagekraft für das "
                   "Folgejahr. Das Ergebnis eines einzelnen Unternehmens ist deshalb kein Beleg in die eine oder "
                   "andere Richtung.")
        help_box("Rechts von der Mitte fand das Modell die Aktie günstig (fairer Wert über dem Kurs), links teuer. "
                 "Oben lief die Aktie im Jahr danach besser als der S&P 500, unten schlechter (Kursänderung der Aktie "
                 "minus Kursänderung des Index). So zählt nicht, dass in guten Börsenjahren fast alles steigt. Grün: "
                 "Die Richtung des Modells stimmte (rechts oben oder links unten), rot: Sie stimmte nicht. Der "
                 "Rückblick nutzt alle gespeicherten Quartalsbewertungen, auch die nach dem gewählten Stichtag. Er "
                 "ist eine Einordnung, kein statistischer Test.")

# --------------------------------------------------------------------------- Alle Zahlen

with st.expander("Alle Zahlen anzeigen (Rohdaten, Kennzahlen, Quellen)"):
    if request.get("run_id"):
        st.caption(f"Gespeichert, run_id {request['run_id']}")
    tab1, tab2, tab3 = st.tabs(["Rohdaten", "Kennzahlen", "Projektion"])
    rows = [(k, fmt(k, val)) for k, val in asdict(x).items() if k not in ("ticker", "sector", "past_years")]
    tab1.dataframe(pd.DataFrame(rows, columns=["Größe", "Wert"]), hide_index=True, width="stretch")
    tab1.dataframe(pd.DataFrame(src.items(), columns=["Größe", "Quelle"]), hide_index=True, width="stretch")
    tab2.dataframe(pd.DataFrame([(k, fmt(k, val)) for k, val in c.items()], columns=["Größe", "Wert"]),
                   hide_index=True, width="stretch")
    tab3.dataframe(pd.DataFrame([asdict(p) for p in v.projection]), hide_index=True, width="stretch")