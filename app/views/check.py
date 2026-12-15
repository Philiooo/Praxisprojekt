"""Seite „Investment-Check“: Soll ich in dieses Unternehmen investieren?

Oben ein Gesamturteil und sechs Kriterien mit Ampel, darunter je Kriterium ein Diagramm.
Die Herleitung des fairen Werts steht auf der Seite „Herleitung“, jede einzelne Zahl im „Rechenweg“.
"""

from datetime import date, datetime, timedelta, timezone

import streamlit as st

from app.domain.scorecard import (GREEN, GREY, RED, YELLOW, Check, cagr, rate_growth, rate_payout, rate_peers,
                                  rate_profitability, rate_stability, rate_valuation, verdict)
from app.domain.explain import cash_story, payout_story, return_story, solidity_story
from app.domain.valuation import ValuationError, peer_group
from app.pipeline.check import cost_by_year, peer_rows, peer_score
from app.pipeline.history import history_dates, load_history, missing_dates, price_series, run_history
from app.pipeline.inputs import sensitivity
from app.pipeline.run import save_valuation
from app.views import charts
from app.views.charts import de, signed
from app.views.state import as_stichtag, company_list, compute, peers_of, require_database, years_of

BADGE = {GREEN: ("green", "erfüllt"), YELLOW: ("orange", "teilweise"), RED: ("red", "nicht erfüllt"),
         GREY: ("gray", "nicht anwendbar")}


def say(text: str) -> None:
    """Erklärsatz im Info-Kasten. "$" muss maskiert werden, sonst liest Markdown es als Formel (LaTeX)."""
    st.info(text.replace("$", "\\$"))


def why(subject: str, lines: list[str | None]) -> None:
    """Aufklappbarer Bereich unter einer Grafik: je Geschäftsjahr ein Satz, warum sich der Wert verändert hat
    (dieselbe Zerlegung wie im Tooltip, domain/explain.py)."""
    lines = [line for line in lines if line]
    if not lines:
        return
    first, last = lines[0].split(":**")[0][2:], lines[-1].split(":**")[0][2:]
    with st.expander(f"Warum hat sich {subject} verändert? ({first}–{last})"):
        st.markdown("\n".join(f"- {line}" for line in lines).replace("$", "\\$"))


def mrd(x: float | None) -> str:
    return "–" if x is None else f"{de(x / 1e9)} Mrd. $"


# --------------------------------------------------------------------------- Eingaben

st.title("Investment-Check")
db = require_database()
companies = {c["ticker"]: c for c in company_list()}
previous = st.session_state.get("request") or {}         # z. B. aus der Bewertungsübersicht geöffnet
start = previous.get("ticker") if previous.get("ticker") in companies else "AAPL"
with st.sidebar:
    ticker = st.selectbox("Unternehmen", list(companies),
                          format_func=lambda t: f"{t} – {companies[t].get('name') or ''}",
                          index=list(companies).index(start) if start in companies else 0)
    day = st.date_input("Stichtag", value=previous.get("day", date(2024, 10, 16)), format="DD.MM.YYYY")
    save = st.checkbox("Ergebnis speichern", value=True)
    if st.button("Bewerten", type="primary", width="stretch"):
        # Auftrag merken: Bei jeder späteren Eingabe läuft das Skript neu, die Bewertung soll stehen bleiben.
        st.session_state.request = dict(ticker=ticker, day=day, beta=None, ratio=None, save=save, saved=False)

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
    request["run_id"] = save_valuation(db, as_stichtag(request["day"]), collected, v, datetime.now(timezone.utc))
    request["saved"] = True

c = v.computed
company = companies.get(v.ticker, {})
financial = v.path == "FCFE"
cost = c["cost_of_equity"] if financial else c["wacc"]
cost_name = "Eigenkapitalkosten" if financial else "WACC"
cash_name = "Jahresüberschuss" if financial else "Free Cashflow (FCFF)"
cash_short = "Jahresüberschuss" if financial else "Free Cashflow"
stichtag = as_stichtag(request["day"])
plotly_config = {"displaylogo": False}

with st.spinner("Lade Geschäftsjahre und Branche …"):
    years = years_of(v.ticker, request["day"], financial)
    group = peer_group(company.get("sector"), v.ticker, company.get("industry"))
    peers = peers_of(group, request["day"]) if group else []
full = [y for y in years if not y["label"].startswith("TTM")]          # vollständige Geschäftsjahre
# Verlauf: fehlende Quartalsbewertungen automatisch nachrechnen (seit Modell 2.3 rund 0,1 s je Stichtag, vorher
# per Knopf). Stichtage, die schon einmal nicht bewertbar waren, werden in dieser Sitzung nicht erneut versucht.
skipped = st.session_state.setdefault("history_skipped", {}).get(v.ticker, {})
missing = [d for d in missing_dates(db, v.ticker, history_dates(db, v.ticker, stichtag)) if d not in skipped]
if missing:
    bar = st.progress(0.0, text=f"Berechne den Verlauf ({len(missing)} Quartalsbewertungen) …")
    errors = run_history(db, v.ticker, missing,
                         lambda n, count: bar.progress(n / count, text=f"Verlauf: Stichtag {n} von {count}"))
    st.session_state.history_skipped[v.ticker] = {**skipped, **errors}
    bar.empty()
history = [r for r in load_history(db, v.ticker) if r["date"] <= stichtag]

# --------------------------------------------------------------------------- Kriterien berechnen

span = min(5, len(full) - 1)
revenue_cagr = cagr(full[-span - 1]["revenue"], full[-1]["revenue"], span) if span > 0 else None
cash_cagr = cagr(full[-span - 1]["cash"], full[-1]["cash"], span) if span > 0 else None
last = years[-1] if years else {}
return_rate = last.get("roe" if financial else "roc")
recent = full[-5:]
payout_sum = sum(y["payout"] for y in recent)
cash_sum = sum(y["cash"] or 0 for y in recent)
rows = peer_rows(financial)
better, total = peer_score(peers, v.ticker, rows)

checks = [
    Check("Bewertung", rate_valuation(v.difference_percent),
          f"Fairer Wert {de(v.intrinsic_value, 2)} $ · Kurs {de(v.market_price, 2)} $",
          f"{signed(v.difference_percent)} – {'unter' if v.difference_percent >= 0 else 'über'}bewertet"),
    Check("Wachstum", rate_growth(revenue_cagr, cash_cagr, c["g_stable"]),
          f"Umsatz {'–' if revenue_cagr is None else signed(revenue_cagr)} p. a. ({span} J.)",
          f"{cash_name} {'–' if cash_cagr is None else signed(cash_cagr)} p. a."),
    Check("Profitabilität", rate_profitability(return_rate, cost),
          f"{'Eigenkapitalrendite' if financial else 'Kapitalrendite'} "
          f"{'–' if return_rate is None else de(return_rate * 100) + ' %'}",
          f"{cost_name} {de(cost * 100, 1)} %"),
    Check("Finanzielle Stabilität", GREY,
          "bei REITs und Versorgern nicht aussagekräftig" if v.company_type == "Dividend" else "bei Banken nicht aussagekräftig",
          "Schulden gehören hier zum Geschäft") if financial else
    Check("Finanzielle Stabilität", rate_stability(c.get("rating")), f"Rating {c.get('rating')}",
          f"Kasse {mrd(last.get('cash_assets'))} · Schulden {mrd(last.get('debt'))}"),
    Check("Ausschüttung", rate_payout(payout_sum, cash_sum),
          f"{de(payout_sum / cash_sum * 100) if cash_sum > 0 else '–'} % vom {cash_short} ausgeschüttet",
          f"{len(recent)} J.: {mrd(payout_sum)} gegen {mrd(cash_sum)}"),
    Check("Branche", rate_peers(better, total),
          f"{better} von {total} Kennzahlen über dem Median" if total else "zu wenige Vergleichsdaten",
          f"{group or ''}-Werte im S&P 500"),
]

# --------------------------------------------------------------------------- Kopf: Urteil und Ampeln

st.subheader(f"{company.get('name') or v.ticker} ({v.ticker}) · Stichtag {request['day']:%d.%m.%Y}")
st.caption(f"{company.get('sector') or 'Sektor unbekannt'} · Geschäftszahlen bis {last.get('label', '–')} · "
           f"{v.path}-Bewertung nach Damodaran")
counts = {light: sum(ch.light == light for ch in checks) for light in (GREEN, YELLOW, RED)}
with st.container(border=True):
    st.markdown(f"### {verdict(checks)}")
    st.caption(f"{counts[GREEN]} {'Kriterium' if counts[GREEN] == 1 else 'Kriterien'} erfüllt, "
               f"{counts[YELLOW]} teilweise, {counts[RED]} nicht erfüllt · Modellindikation, keine Anlageberatung.")
for start in (0, 3):
    for column, check in zip(st.columns(3), checks[start:start + 3]):
        with column.container(border=True):
            color, label = BADGE[check.light]
            st.badge(f"{check.name}: {label}", color=color)
            st.markdown(f"**{check.headline}**".replace("$", "\\$"))
            st.caption(check.detail.replace("$", "\\$"))

# --------------------------------------------------------------------------- 1 Bewertung

with st.container(border=True):
    st.subheader("1 · Ist die Aktie günstig?")
    st.caption("Fairer Wert, Spanne bei geänderten Annahmen und Kurs auf einer Achse; darunter der Verlauf je Quartal. "
               "Kaufzone: fairer Wert mindestens 20 % über dem Kurs, „Nicht kaufen“: mindestens 20 % darunter.")
    t_rows = charts.tornado_rows(sensitivity(collected, v), v, cost_name)
    low = min([v.intrinsic_value] + [r[2] for r in t_rows])
    high = max([v.intrinsic_value] + [r[1] for r in t_rows])
    st.plotly_chart(charts.value_band(v, low, high), width="stretch", config=plotly_config)
    if len(history) >= 2:
        prices = price_series(db, v.ticker, history[0]["date"] - timedelta(days=30), stichtag)
        st.plotly_chart(charts.history_zones(history, prices), width="stretch", config=plotly_config)
        in_buy = sum(r["fair_value"] / r["price"] - 1 >= 0.2 for r in history)
        say(f"Der faire Wert liegt **{de(abs(v.difference_percent) * 100, 1)} % "
            f"{'über' if v.difference_percent >= 0 else 'unter'}** dem Kurs ({v.investment_signal}). "
            f"In den letzten {len(history)} Quartalen lag die Aktie **{in_buy}-mal** in der Kaufzone.")

# --------------------------------------------------------------------------- 2 Wachstum

with st.container(border=True):
    st.subheader("2 · Wächst das Unternehmen?")
    st.caption(f"Umsatz und {cash_name} je Geschäftsjahr; die letzte Säule sind die letzten vier Quartale (TTM). "
               "Gelb über den Säulen: Veränderung zum Vorjahr in Prozent; rote Säulen sind Verlustjahre, dort bezieht "
               "sich die Prozentzahl auf die Höhe des Verlusts (+ = mehr Verlust); beim Wechsel über die Null "
               "„ins Plus“ oder „ins Minus“. "
               "Grün, wenn der Umsatz mindestens 2 %-Punkte schneller wächst als das Dauerwachstum des Modells und "
               "der Cashflow mitwächst. **Warum sich der Wert verändert hat: mit der Maus über eine Säule oder unten aufklappen.**")
    st.plotly_chart(charts.growth_bars(years, cash_name, financial), width="stretch", config=plotly_config)
    margins = [y["cash"] / y["revenue"] for y in full[-span - 1:] if y["cash"] is not None and y["revenue"]]
    say(f"Über {span} Jahre wuchs der Umsatz um **{'–' if revenue_cagr is None else signed(revenue_cagr)} pro Jahr**, "
        f"der {cash_name} um **{'–' if cash_cagr is None else signed(cash_cagr)}**. Zum Vergleich: Das Modell "
        f"rechnet langfristig mit {de(c['g_stable'] * 100, 2)} %."
        + (f" Vom Umsatz blieben im Schnitt **{de(sum(margins) / len(margins) * 100)} %** als {cash_short} übrig "
           f"({full[-span - 1]['label']}: {de(margins[0] * 100)} %, zuletzt {de(margins[-1] * 100)} %)."
           if len(margins) == span + 1 else ""))
    why(f"der {cash_short}" if not financial else "der Jahresüberschuss",
        [cash_story(p, y, financial, cash_short) for p, y in zip(full, full[1:])])

# --------------------------------------------------------------------------- 3 Profitabilität

with st.container(border=True):
    st.subheader("3 · Verdient es gut?")
    st.caption(f"{'Eigenkapitalrendite' if financial else 'Kapitalrendite'} gegen {cost_name} (gepunktet). Liegt die Rendite "
               "darüber, schafft das Unternehmen Wert (Linie und Fläche grün), liegt sie darunter, vernichtet es Wert "
               "(rot). Die Ampel ist grün ab 2 %-Punkten Vorsprung. Die Kapitalkosten "
               "früherer Jahre stammen aus den gespeicherten Quartalsbewertungen."
               + ("" if financial else " Zum Kapital zählt auch die Forschung und Entwicklung der letzten 2 bis 10 "
                                       "Jahre (je nach Branche, Damodaran).")
               + " **Warum sich die Rendite verändert hat: mit der Maus über einen Punkt oder unten aufklappen.**")
    costs = cost_by_year(years, history)
    costs[-1] = cost                                          # letzte Säule: Kapitalkosten dieser Bewertung
    if all(k is None for k in costs[:-1]):                    # keine früheren Bewertungen (nicht bewertbar)
        costs = [cost] * len(years)
        st.caption(f"Für frühere Jahre liegt keine Bewertung vor; dort gilt der heutige {cost_name}.")
    st.plotly_chart(charts.returns_chart(years, costs, financial), width="stretch", config=plotly_config)
    if return_rate is not None:
        say(f"Mit jedem investierten Dollar verdient das Unternehmen **{de(return_rate * 100)} Cent** nach Steuern – "
            f"die Kapitalgeber erwarten **{de(cost * 100, 1)} Cent**.")
    cost_of = dict(zip((y["label"] for y in years), costs))
    why("die Eigenkapitalrendite" if financial else "die Kapitalrendite",
        [return_story(p, y, cost_of.get(y["label"]), financial) for p, y in zip(full, full[1:])])

# --------------------------------------------------------------------------- 4 Stabilität

if not financial:
    with st.container(border=True):
        st.subheader("4 · Ist es finanziell solide?")
        st.caption("Kasse und Wertpapiere gegen Schulden zum Ende jedes Geschäftsjahres. Das Rating ergibt sich aus "
                   "der Zinsdeckung (EBIT ÷ Zinsaufwand, Damodaran): grün ab A-, rot schlechter als BBB. "
                   "**Wohin das Geld geflossen ist: mit der Maus über eine Säule oder unten aufklappen.**")
        st.plotly_chart(charts.solidity_chart(years), width="stretch", config=plotly_config)
        net = last.get("cash_assets", 0) - last.get("debt", 0)
        say(f"Synthetisches Rating **{c.get('rating')}**. "
            + (f"Die Kasse übersteigt die Schulden um **{mrd(net)}** – das Unternehmen könnte alles sofort tilgen."
               if net >= 0 else f"Die Schulden übersteigen die Kasse um **{mrd(-net)}**."))
        why("die Nettokasse (Kasse − Schulden)", [solidity_story(p, y) for p, y in zip(full, full[1:])])

# --------------------------------------------------------------------------- 5 Ausschüttung

with st.container(border=True):
    st.subheader(f"{'4' if financial else '5'} · Was kommt bei mir als Aktionär an?")
    st.caption(f"Balken: Dividenden und Aktienrückkäufe (zählen wie Dividenden). Linie: {cash_name}, aus dem die "
               "Ausschüttung bezahlt wird. Grün, wenn die Ausschüttung der letzten 5 Jahre gedeckt ist, rot ab "
               "25 % darüber. **Ob der Cashflow reicht und woher eine Lücke kam: mit der Maus über eine Säule oder unten aufklappen.**")
    st.plotly_chart(charts.payout_chart(years, cash_name, financial), width="stretch", config=plotly_config)
    if cash_sum > 0:
        share = payout_sum / cash_sum
        say(f"In den letzten {len(recent)} Jahren gingen **{mrd(payout_sum)}** an die Aktionäre – "
            f"**{de(share * 100)} %** vom {cash_short}. "
            + ("Die Ausschüttung ist vollständig verdient." if share <= 1 else
               "Ein Teil wird aus der Kasse oder mit Schulden bezahlt – auf Dauer geht das nicht."))
    why("die Ausschüttung", [payout_story(p, y, financial, cash_short) for p, y in zip(full, full[1:])])

# --------------------------------------------------------------------------- 6 Branche

with st.container(border=True):
    st.subheader(f"{'5' if financial else '6'} · Wie steht es im Vergleich zur Konkurrenz?")
    st.caption(f"Jede Kennzahl als Platz unter allen {group or ''}-Werten im S&P 500 am Stichtag: "
               "rechts = besser als die meisten.")
    if total:
        st.plotly_chart(charts.peer_position(peers, [v.ticker], rows), width="stretch", config=plotly_config)
        say(f"{v.ticker} ist in **{better} von {total}** Kennzahlen besser als das mittlere Unternehmen der Branche. "
            "Details auf der Seite **Branche**.")
    else:
        st.caption("Zu wenige Vergleichsdaten für diesen Stichtag.")
