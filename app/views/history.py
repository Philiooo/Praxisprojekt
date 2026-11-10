"""Seite „Verlauf“: fairer Wert je Quartal gegenüber dem Kurs – mit Zonen, Details per Klick und Rückblick."""

from datetime import datetime, timedelta, timezone

import pandas as pd
import streamlit as st

from app.db.schema import DCF_RESULTS
from app.pipeline.history import backtest, history_dates, load_history, missing_dates, price_series, run_history
from app.views import charts
from app.views.charts import de
from app.views.state import company_list, require_database


def say(text: str) -> None:
    st.info(text.replace("$", "\\$"))


def help_box(text: str) -> None:
    with st.expander("So liest du das Diagramm"):
        st.write(text.replace("$", "\\$"))


def picked_index(event) -> int | None:
    """Welcher Punkt wurde angeklickt? Die Punkte tragen ihre Zeilennummer als customdata."""
    for point in (event.selection.points if event and event.selection else []):
        data = point.get("customdata")
        if isinstance(data, list):
            data = data[0] if data else None
        if data is not None:
            return int(data)
    return None


def key_events(rows: list[dict]) -> tuple[list[tuple[int, str]], str]:
    """Höchster fairer Wert und stärkster Rückgang von einem Quartal zum nächsten – mit dem Grund,
    der sich am stärksten verändert hat. Rückgabe: (Beschriftungen fürs Diagramm, Erklärsatz)."""
    peak = max(range(len(rows)), key=lambda i: rows[i]["fair_value"])
    p = rows[peak]
    notes = [(peak, f"Höchster Wert {de(p['fair_value'])} $<br>Startwachstum {de((p['growth'] or 0) * 100, 1)} %")]
    sentence = (f"Am höchsten war der faire Wert am **{p['date']:%d.%m.%Y}** mit **{de(p['fair_value'], 2)} $** – "
                f"damals rechnete das Modell mit **{de((p['growth'] or 0) * 100, 1)} %** Startwachstum.")
    if len(rows) > 1:
        drop = min(range(1, len(rows)), key=lambda i: rows[i]["fair_value"] - rows[i - 1]["fair_value"])
        before, after = rows[drop - 1], rows[drop]
        if after["fair_value"] < before["fair_value"]:
            rate_change = (after["discount_rate"] or 0) - (before["discount_rate"] or 0)
            growth_change = (after["growth"] or 0) - (before["growth"] or 0)
            if rate_change >= 0.005:
                reason = (f"Kapitalkosten stiegen von {de(before['discount_rate'] * 100, 1)} % auf "
                          f"{de(after['discount_rate'] * 100, 1)} %")
            elif growth_change <= -0.01:
                reason = (f"Startwachstum fiel von {de((before['growth'] or 0) * 100, 1)} % auf "
                          f"{de((after['growth'] or 0) * 100, 1)} %")
            else:
                reason = (f"Cashflow ging von {de(before['cash_flow'] / 1e9, 1)} auf "
                          f"{de(after['cash_flow'] / 1e9, 1)} Mrd. $")
            notes.append((drop, f"Stärkster Rückgang:<br>{reason}"))
            sentence += (f" Der stärkste Rückgang kam zum **{after['date']:%d.%m.%Y}** "
                         f"(von {de(before['fair_value'], 2)} $ auf {de(after['fair_value'], 2)} $): {reason}.")
    return notes, sentence



db = require_database()
st.title("Verlauf")
companies = {c["ticker"]: c for c in company_list()}
default = (st.session_state.get("request") or {}).get("ticker", "AAPL")
ticker = st.selectbox("Unternehmen", list(companies), format_func=lambda t: f"{t} – {companies[t].get('name') or ''}",
                      index=list(companies).index(default) if default in companies else 0)
st.caption("Für jedes Quartal wird eine komplette Bewertung gerechnet – Stichtag ist jeweils 45 Tage nach dem "
           "Quartalsende, wenn die Zahlen veröffentlicht sind. Beta: Regression der 60 Monate vor dem jeweiligen Stichtag.")

# --------------------------------------------------------------------------- fehlende Stichtage nachrechnen

now = datetime.now(timezone.utc)
dates = history_dates(db, ticker, now)
skipped = st.session_state.setdefault("history_skipped", {}).get(ticker, {})     # Stichtag -> Fehlermeldung
missing = [d for d in missing_dates(db, ticker, dates) if d not in skipped]
if missing:
    with st.container(border=True):
        st.write(f"**{len(missing)} von {len(dates)}** Quartals-Stichtagen sind für {ticker} noch nicht bewertet.")
        st.caption("Die Bewertungen werden gespeichert und müssen nur einmal gerechnet werden "
                   "(etwa 1–2 Sekunden je Stichtag).")
        if st.button("Fehlende Stichtage jetzt bewerten", type="primary"):
            bar = st.progress(0.0, text="Rechne …")
            errors = run_history(db, ticker, missing,
                                 lambda n, total: bar.progress(n / total, text=f"Stichtag {n} von {total}"))
            st.session_state.history_skipped[ticker] = {**skipped, **errors}   # nicht noch einmal versuchen
            st.rerun()
if skipped:
    with st.expander(f"{len(skipped)} Stichtage nicht bewertbar"):
        for day, message in sorted(skipped.items()):
            st.write(f"{day:%d.%m.%Y}: {message}")

rows = load_history(db, ticker)
if not rows:
    st.info("Für dieses Unternehmen gibt es noch keine Bewertungen im Verlauf.")
    st.stop()
prices = price_series(db, ticker, rows[0]["date"] - timedelta(days=30), now)
last = rows[-1]
latest = prices[-1] if prices else {"date": last["date"], "close": last["price"]}    # neuester Kurs in der Datenbank
plotly_config = {"displaylogo": False}
st.subheader(f"{companies[ticker].get('name') or ticker} ({ticker}) · fairer Wert je Quartal "
             f"{rows[0]['date']:%Y}–{rows[-1]['date']:%Y}")

m1, m2, m3, m4 = st.columns(4)
m1.metric("Bewertungen", len(rows), border=True, help="Ein Stichtag je Quartal")
m2.metric("Aktueller fairer Wert", f"{de(last['fair_value'], 2)} $", f"Stichtag {last['date']:%d.%m.%Y}",
          delta_color="off", border=True)
m3.metric("Kurs", f"{de(latest['close'], 2)} $", f"vom {latest['date']:%d.%m.%Y}", delta_color="off", border=True)
deviation = last["fair_value"] / latest["close"] - 1          # gleiche Definition wie überall: (Wert − Kurs) ÷ Kurs
m4.metric("Abweichung", charts.signed(deviation), "unterbewertet" if deviation >= 0 else "überbewertet",
          delta_color="normal" if deviation >= 0 else "inverse", border=True,
          help="Letzter fairer Wert gegenüber dem neuesten Kurs")

# --------------------------------------------------------------------------- A / B: fairer Wert und Kurs

with st.container(border=True):
    st.subheader("Fairer Wert und Kurs")
    st.caption("Wo lag der berechnete Wert im Vergleich zum Aktienkurs? Auf einen Punkt des fairen Werts klicken "
               "zeigt die Details dieser Bewertung.")
    view = st.segmented_control("Ansicht", ["Zwei Linien", "Ampel-Zonen"], default="Zwei Linien")
    notes, events = key_events(rows)
    fig = charts.history_zones(rows, prices) if view == "Ampel-Zonen" else charts.history_lines(rows, prices, notes)
    event = st.plotly_chart(fig, width="stretch", config=plotly_config, on_select="rerun", selection_mode="points",
                            key=f"history_{ticker}_{view}")
    above = sum(r["price"] > r["fair_value"] for r in rows)
    say(f"In **{above} von {len(rows)}** Quartalen lag der Kurs **über** dem fairen Wert. "
        f"Der faire Wert schwankte zwischen **{de(min(r['fair_value'] for r in rows), 2)} $** und "
        f"**{de(max(r['fair_value'] for r in rows), 2)} $**. {events}")
    help_box("Zwei Linien: Gelb ist der Aktienkurs, Blau der faire Wert je Quartal. Unten zeigen die Balken, wie weit "
            "der faire Wert über (grün = unterbewertet) oder unter (rot = überbewertet) dem Kurs lag. Ampel-Zonen: "
            "Grenzen nach WI Tab. 6.3. Unter der grünen Linie liegt der faire Wert mindestens 20 % über dem Kurs "
            "(„Kaufen“), über der roten Linie mindestens 20 % darunter („Nicht kaufen“), im blauen Band dazwischen "
            "„Beobachten/Halten“. Mit den Knöpfen 1 J / 3 J / 5 J / Max lässt sich der Zeitraum wählen.")

    index = picked_index(event)
    if index is not None and index < len(rows):
        r = rows[index]
        with st.container(border=True):
            st.markdown(f"**Ausgewählt: Stichtag {r['date']:%d.%m.%Y}** · {r['signal']}")
            d1, d2, d3, d4 = st.columns(4)
            d5, d6, d7, d8 = st.columns(4)
            d1.metric("Fairer Wert", f"{de(r['fair_value'], 2)} $", border=True)
            d2.metric("Kurs", f"{de(r['price'], 2)} $", border=True)
            d3.metric("WACC" if r["path"] == "FCFF" else "EK-Kosten", f"{de(r['discount_rate'] * 100, 2)} %",
                      border=True)
            d4.metric("Beta", de(r["beta"], 2), border=True)
            d5.metric(r["path"], f"{de(r['cash_flow'] / 1e9, 1)} Mrd. $", border=True)
            d6.metric("Startwachstum", f"{de((r['growth'] or 0) * 100, 1)} %", border=True)
            d7.metric("Risikoloser Zins", f"{de(r['risk_free_rate'] * 100, 2)} %", border=True)
            d8.metric("Terminal-Anteil", f"{de(r['terminal_share'] * 100)} %", border=True)
            if st.button("Diese Bewertung öffnen →"):
                st.session_state.request = dict(ticker=ticker, day=r["date"].date(), beta=None, ratio=None,
                                                save=False, saved=True)
                st.switch_page("views/valuation.py")

# --------------------------------------------------------------------------- I: Rückblick

points = backtest(rows, prices)
if len(points) >= 4:
    with st.container(border=True):
        st.subheader("Rückblick: Hätte das Modell geholfen?")
        st.caption("Was das Modell am Stichtag sagte (links/rechts) und was der Kurs im Jahr danach wirklich machte "
                   "(oben/unten).")
        st.plotly_chart(charts.backtest_chart(points), width="stretch", config=plotly_config)
        rose = sum(p["next_year"] > 0 for p in points)
        right = sum((p["model"] > 0) == (p["next_year"] > 0) for p in points)
        say(f"Der Kurs stieg nach **{rose} von {len(points)}** Stichtagen. Die Richtung des Modells (günstig → steigt, "
            f"teuer → fällt) traf in **{right} von {len(points)}** Fällen zu.")
        help_box("Jeder Punkt ist eine frühere Bewertung. Rechts von der Mitte fand das Modell die Aktie günstig "
                 "(fairer Wert über dem Kurs), links teuer. Oben ist der Kurs im Jahr danach gestiegen, unten gefallen. "
                 "Wäre das Modell ein guter Kauf-Ratgeber, lägen die Punkte rechts oben und links unten.")

# --------------------------------------------------------------------------- alle gespeicherten Bewertungen

with st.expander("Alle gespeicherten Bewertungen (Tabelle)"):
    fields = {"_id": 0, "created_at": 1, "ticker": 1, "valuation_date": 1, "path": 1, "company_type": 1,
              "intrinsic_value": 1, "market_price": 1, "difference_percent": 1, "investment_signal": 1,
              "model_version": 1, "series": 1, "run_id": 1}
    docs = list(db[DCF_RESULTS].find({"ticker": ticker}, fields).sort("created_at", -1).limit(500))
    table = pd.DataFrame(docs)
    table["created_at"] = table["created_at"].dt.tz_convert("Europe/Berlin")   # UTC -> deutsche Zeit
    table["difference_percent"] *= 100
    st.dataframe(
        table, hide_index=True, width="stretch",
        column_order=["created_at", "valuation_date", "series", "path", "company_type", "intrinsic_value",
                      "market_price", "difference_percent", "investment_signal", "model_version", "run_id"],
        column_config={
            "created_at": st.column_config.DatetimeColumn("Berechnet am", format="DD.MM.YYYY HH:mm"),
            "valuation_date": st.column_config.DateColumn("Stichtag", format="DD.MM.YYYY"),
            "series": "Reihe",
            "path": "Pfad",
            "company_type": "Typ",
            "intrinsic_value": st.column_config.NumberColumn("Fairer Wert $", format="%.2f"),
            "market_price": st.column_config.NumberColumn("Kurs $", format="%.2f"),
            "difference_percent": st.column_config.NumberColumn("Abweichung %", format="%+.1f"),
            "investment_signal": "Indikation",
            "model_version": "Modell",
            "run_id": "run_id",
        },
    )
    st.caption(f"{len(table)} Bewertungen. Gespeicherte Ergebnisse werden nie überschrieben (append-only).")