"""Plotly-Diagramme für alle Seiten. Jede Funktion bekommt fertige Zahlen und gibt eine Figur zurück."""

from datetime import date
import statistics

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from app.domain.valuation import SIGNAL_THRESHOLD, Valuation

# Farblogik: jede Größe hat überall dieselbe Farbe (passend zum Farbschema in .streamlit/config.toml)
COLORS = {
    "cashflow": "#85B7EB",     # Cashflow im jeweiligen Jahr
    "present": "#378ADD",      # Wert heute (Barwert)
    "terminal": "#AFA9EC",     # Terminal Value
    "plus": "#97C459",         # erhöht den Wert
    "minus": "#F09595",        # verringert den Wert
    "price": "#B4B2A9",        # Börsenkurs
    "highlight": "#FAC775",    # hervorgehobenes Unternehmen
    "grid": "#1B3354",
    "text": "#E6F1FB",
}
MIO = 1e6


def de(x: float, digits: int = 0) -> str:
    """Zahl im deutschen Format: 1234.5 -> '1.234,5'."""
    return f"{x:,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def style(fig: go.Figure, height: int = 340, **layout) -> go.Figure:
    """Einheitliches Aussehen: transparenter Hintergrund, dezentes Gitter, deutsche Trennzeichen."""
    settings = dict(
        height=height, margin=dict(l=10, r=10, t=30, b=10), paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)", font=dict(color=COLORS["text"]), separators=",.",
        legend=dict(orientation="h", y=1.12),
    )
    settings.update(layout)          # eigene Angaben (z. B. margin, legend) überschreiben die Standardwerte
    fig.update_layout(**settings)
    fig.update_xaxes(gridcolor=COLORS["grid"], zerolinecolor=COLORS["grid"])
    fig.update_yaxes(gridcolor=COLORS["grid"], zerolinecolor=COLORS["grid"])
    return fig

def year_labels(v: Valuation, start_year: int) -> list[str]:
    """Projektionsjahre als Kalenderjahre: Jahr 1 = Stichtagsjahr + 1."""
    return [str(start_year + p.year) for p in v.projection]
# --------------------------------------------------------------------------- Schritt 2


def base_year_steps(v: Valuation, x) -> list[dict]:
    """Die Positionen vom Ausgangswert zum freien Cashflow – mit Formel und Quelle für die Erklärung."""
    c = v.computed
    if v.path == "FCFF":
        taxes = x.ebit * c["tax_rate"]
        return [
            dict(name="Umsatz", kind="absolute", value=x.revenue,
                 formula="Summe revenue der letzten 4 Quartale", text="Alles, was in 12 Monaten verkauft wurde."),
            dict(name="Operative Kosten", kind="relative", value=-(x.revenue - x.ebit),
                 formula="Umsatz − EBIT", text="Herstellkosten, Forschung, Vertrieb und Verwaltung."),
            dict(name="EBIT", kind="total", value=x.ebit,
                 formula="Summe operatingIncome der letzten 4 Quartale", text="Operatives Ergebnis vor Zinsen und Steuern."),
            dict(name="Steuern", kind="relative", value=-taxes,
                 formula=f"EBIT × Steuersatz ({de(c['tax_rate'] * 100, 2)} %)", text="Steuern auf das operative Ergebnis (3.3)."),
            dict(name="EBIT nach Steuern", kind="total", value=c["after_tax_ebit"],
                 formula="EBIT × (1 − Steuersatz)", text="Operativer Gewinn nach Steuern."),
            dict(name="Netto-Reinvestition", kind="relative", value=-c["reinvestment"],
                 formula=f"CapEx − Abschreibungen + ΔWorking Capital = {de(x.capex / MIO)} − "
                         f"{de(x.depreciation_amortization / MIO)} + ({de(x.delta_working_capital / MIO)}) Mio.",
                 text="Was investiert werden muss, um zu wachsen. Ist sie negativ, erhöht sie den Cashflow."),
            dict(name="FCFF", kind="total", value=c["fcff"],
                 formula="EBIT nach Steuern × (1 − Reinvestitionsquote) (3.6)",
                 text="Frei verfügbares Geld für Aktionäre und Gläubiger – Ausgangspunkt der Bewertung."),
        ]
    return [
        dict(name="Jahresüberschuss", kind="absolute", value=x.net_income,
             formula="Summe netIncome der letzten 4 Quartale", text="Gewinn nach Zinsen und Steuern."),
        dict(name="Eigenkapital-Reinvestition", kind="relative", value=-c["equity_reinvestment"],
             formula="Jahresüberschuss − Dividenden − Netto-Rückkäufe (3.9)",
             text="Der Teil des Gewinns, der im Unternehmen bleibt, um zu wachsen."),
        dict(name="FCFE", kind="total", value=c["fcfe"],
             formula="Dividenden + Netto-Aktienrückkäufe (3.7)",
             text="Was tatsächlich an die Aktionäre fließt – Ausgangspunkt der Bewertung."),
    ]


def base_year_waterfall(steps: list[dict]) -> go.Figure:
    """Wasserfall in Mrd. $; Erklärung und Formel jeder Position stehen im Tooltip."""
    fig = go.Figure(go.Waterfall(
        x=[s["name"].replace(" ", "<br>").replace("Netto-", "Netto-<br>") for s in steps],
        y=[s["value"] / 1e9 if s["kind"] != "total" else 0 for s in steps],
        measure=[s["kind"] for s in steps],
        text=[("+" if s["value"] > 0 else "−") * (s["kind"] == "relative") + f"{de(abs(s['value']) / 1e9, 1)}"
              for s in steps], textposition="outside",
        customdata=[[s["text"], s["formula"]] for s in steps],
        increasing=dict(marker_color=COLORS["plus"]), decreasing=dict(marker_color=COLORS["minus"]),
        totals=dict(marker_color=COLORS["cashflow"]), connector=dict(line=dict(color="#5F7FA6", width=1, dash="dot")),
        hovertemplate="<b>%{x}</b><br>%{customdata[0]}<br><i>%{customdata[1]}</i><extra></extra>",
    ))
    top = max(s["value"] for s in steps) / 1e9
    return style(fig, 380, yaxis=dict(title="Mrd. $", range=[0, top * 1.15]), xaxis=dict(tickangle=0),
                 showlegend=False, margin=dict(l=10, r=10, t=30, b=10))


# --------------------------------------------------------------------------- Schritt 3 und 4


# --------------------------------------------------------------------------- Schritt 7


def above_risk_free(grid: dict, risk_free: float) -> list[bool]:
    """Spalten der Sensitivitätstabelle, deren Dauerwachstum über dem risikolosen Zins liegt (verletzt Regel 3.18)."""
    return [g > risk_free + 1e-9 for g in grid["growth_rates"]]


# =========================================================================== Neue Grafiken (Bewertungsseite)


def signed(x: float, digits: int = 1) -> str:
    """Prozent mit Vorzeichen: 0.061 -> '+6,1 %', -0.061 -> '−6,1 %'."""
    return f"{'+' if x >= 0 else '−'}{de(abs(x) * 100, digits)} %"


def value_band(v: Valuation, low: float, high: float) -> go.Figure:
    """Grafik 1: Wert, Kurs, Abstand, Unsicherheit und Einstufung auf einer Dollar-Achse.
    Farbzonen nach WI Tab. 6.3 – in Dollar umgerechnet: Fairer Wert unter Kurs × 0,8 = Nicht kaufen,
    über Kurs × 1,2 = Kaufen, dazwischen Beobachten/Halten. Balken = Spanne aus der Sensitivität (Tornado)."""
    price, fair = v.market_price, v.intrinsic_value
    sell, buy = price * (1 - SIGNAL_THRESHOLD), price * (1 + SIGNAL_THRESHOLD)
    right = max(buy * 1.25, high * 1.1)
    fig = go.Figure()
    for x0, x1, color, label in [(0, sell, "rgba(163,45,45,0.45)", "Nicht kaufen"),
                                 (sell, buy, "rgba(143,168,200,0.15)", "Beobachten / Halten"),
                                 (buy, right, "rgba(59,109,17,0.55)", "Kaufen")]:
        fig.add_shape(type="rect", x0=x0, x1=x1, y0=0, y1=1, yref="paper", fillcolor=color, line=dict(width=0),
                      layer="below")
        fig.add_annotation(x=(x0 + x1) / 2, y=1, yref="paper", yanchor="bottom", showarrow=False, text=label,
                           font=dict(color="#8FA8C8", size=12))
    fig.add_scatter(x=[low, high], y=[0, 0], mode="lines", line=dict(color=COLORS["cashflow"], width=14),
                    hovertemplate=f"Spanne bei geänderten Annahmen: {de(low)}–{de(high)} $<extra></extra>",
                    showlegend=False)
    fig.add_scatter(x=[fair], y=[0], mode="markers+text", marker=dict(symbol="diamond", size=22, color="white",
                    line=dict(color=COLORS["present"], width=2)), text=[f"<b>Fairer Wert {de(fair, 2)} $</b>"],
                    textposition="bottom center", showlegend=False, hoverinfo="skip")
    fig.add_vline(x=price, line=dict(color=COLORS["highlight"], width=3))
    fig.add_annotation(x=price, y=0.92, yref="paper", showarrow=False, xanchor="left", xshift=6,
                       text=f"<b>Kurs {de(price, 2)} $</b>", font=dict(color=COLORS["highlight"]))
    fig.add_annotation(x=(low + high) / 2, y=0, ax=0, ay=-34, showarrow=False, yshift=22,
                       text=f"Spanne {de(low)}–{de(high)} $", font=dict(color=COLORS["cashflow"], size=12))
    return style(fig, 230, margin=dict(l=10, r=10, t=30, b=10),
                 xaxis=dict(range=[0, right], ticksuffix=" $", showgrid=False, zeroline=False),
                 yaxis=dict(visible=False, range=[-1, 1]))


def tornado_rows(grid: dict, v: Valuation, discount_name: str) -> list[tuple[str, float, float]]:
    """(Annahme, Wert bei günstiger Änderung, Wert bei ungünstiger Änderung)."""
    val, b = grid["values"], v.bridge
    swing = 0.10 * (b["pv_cash_flows"] + b["pv_terminal"]) / b["diluted_shares"]     # Cashflows ±10 % wirken linear
    rows = [(f"{discount_name} ±1 %-Punkt", val[1][2], val[3][2]),
            ("Dauerwachstum ±0,5 %-Punkt", val[2][3], val[2][1]),
            ("Free Cashflow heute ±10 %", v.intrinsic_value + swing, v.intrinsic_value - swing)]
    rows = [r for r in rows if r[1] is not None and r[2] is not None]
    return sorted(rows, key=lambda r: r[1] - r[2])          # größte Wirkung oben


def tornado(rows: list[tuple[str, float, float]], v: Valuation) -> go.Figure:
    base, price = v.intrinsic_value, v.market_price
    fig = go.Figure()
    fig.add_bar(y=[r[0] for r in rows], x=[r[1] - base for r in rows], base=base, orientation="h",
                marker_color=COLORS["plus"], name="günstige Richtung", text=[f"{de(r[1])} $" for r in rows],
                textposition="outside", hovertemplate="%{y}: %{text}<extra></extra>")
    fig.add_bar(y=[r[0] for r in rows], x=[r[2] - base for r in rows], base=base, orientation="h",
                marker_color=COLORS["minus"], name="ungünstige Richtung", text=[f"{de(r[2])} $" for r in rows],
                textposition="outside", hovertemplate="%{y}: %{text}<extra></extra>")
    fig.add_vline(x=base, line=dict(color="white", width=2))
    fig.add_vline(x=price, line=dict(color=COLORS["highlight"], dash="dash"))
    fig.add_annotation(x=base, y=1.1, yref="paper", showarrow=False, text=f"Basis {de(base)} $")
    fig.add_annotation(x=price, y=1.1, yref="paper", showarrow=False, text="Kurs", font=dict(color=COLORS["highlight"]))
    values = [base, price] + [r[1] for r in rows] + [r[2] for r in rows]
    span = max(values) - min(values)
    return style(fig, 300, barmode="overlay", xaxis=dict(ticksuffix=" $", range=[min(values) - span * 0.15,
                                                                               max(values) + span * 0.15]),
                 legend=dict(orientation="h", y=-0.2))


def cashflow_history_chart(history: list[dict], v: Valuation, day: date) -> go.Figure:
    """Grafik G: Free Cashflow der letzten Jahre (Ist) und die Annahme des Modells ab dem Stichtag."""
    name = "FCFF" if v.path == "FCFF" else "FCFE"
    base = v.computed["fcff" if v.path == "FCFF" else "fcfe"] / 1e9
    future_x = [day] + [date(day.year + p.year, day.month, min(day.day, 28)) for p in v.projection]
    fig = go.Figure()
    fig.add_scatter(x=[h["period_end"] for h in history], y=[h["value"] / 1e9 for h in history],
                    name=f"{name} der letzten 12 Monate (Ist)", mode="lines+markers", fill="tozeroy",
                    fillcolor="rgba(55,138,221,0.2)", line=dict(color=COLORS["present"], width=3), marker=dict(size=5),
                    hovertemplate="%{x|%m/%Y}: %{y:,.1f} Mrd. $<extra>Ist</extra>")
    fig.add_scatter(x=future_x, y=[base] + [p.cash_flow / 1e9 for p in v.projection], name="Annahme des Modells",
                    mode="lines+markers", line=dict(color=COLORS["cashflow"], width=3, dash="dash"),
                    hovertemplate="%{x|%Y}: %{y:,.1f} Mrd. $<extra>Annahme</extra>")
    g_stable = v.computed["g_stable"]                      # Vergleich: sofort nur noch Dauerwachstum, ohne Hochphase
    fig.add_scatter(x=future_x, y=[base * (1 + g_stable) ** i for i in range(len(future_x))],
                    name=f"Zum Vergleich: heutiger Cashflow + {de(g_stable * 100, 2)} % p. a., Reinvestition unverändert",
                    mode="lines", line=dict(color="#8FA8C8", width=1.5, dash="dot"), hoverinfo="skip")
    fig.add_shape(type="line", x0=day, x1=day, y0=0, y1=1, yref="paper", line=dict(color=COLORS["highlight"], width=1.5))
    fig.add_annotation(x=day, y=1.0, yref="paper", yanchor="bottom", showarrow=False, text="Stichtag",
                       font=dict(color=COLORS["highlight"]))
    return style(fig, 420, yaxis=dict(title=f"{name} in Mrd. $", rangemode="tozero"),
                 legend=dict(orientation="h", y=1.14), margin=dict(l=10, r=10, t=60, b=10))


# =========================================================================== Seite „Verlauf“ (A, B, I)

ZOOM = dict(buttons=[dict(count=1, label="1 J", step="year", stepmode="backward"),
                     dict(count=3, label="3 J", step="year", stepmode="backward"),
                     dict(count=5, label="5 J", step="year", stepmode="backward"),
                     dict(step="all", label="Max")],
            bgcolor="#11223A", activecolor="#378ADD", font=dict(color="#E6F1FB"),
            x=1, xanchor="right", y=1.02, yanchor="bottom")          # rechts oben, damit es die Legende nicht verdeckt


def history_zones(rows: list[dict], prices: list[dict]) -> go.Figure:
    """Grafik B: dieselben Daten als Zonen nach WI Tab. 6.3 – Kurs, bei dem der faire Wert 20 % darüber bzw.
    darunter liegt: unter fairer Wert ÷ 1,2 = Kaufen, über fairer Wert ÷ 0,8 = Nicht kaufen, dazwischen Halten."""
    x = [r["date"] for r in rows] + ([prices[-1]["date"]] if prices else [])
    fair = [r["fair_value"] for r in rows] + ([rows[-1]["fair_value"]] if prices else [])
    buy = [v / (1 + SIGNAL_THRESHOLD) for v in fair]           # Abweichung ≥ +20 %
    sell = [v / (1 - SIGNAL_THRESHOLD) for v in fair]          # Abweichung ≤ −20 %
    fig = go.Figure()
    fig.add_scatter(x=x, y=sell, line=dict(color=COLORS["minus"], width=1.5, dash="dot", shape="hv"),
                    name="Grenze „Nicht kaufen“ (Wert 20 % unter Kurs)", hovertemplate="%{y:,.2f} $<extra></extra>")
    fig.add_scatter(x=x, y=buy, line=dict(color=COLORS["plus"], width=1.5, dash="dot", shape="hv"), fill="tonexty",
                    fillcolor="rgba(55,138,221,0.22)", name="Grenze „Kaufen“ (Wert 20 % über Kurs)",
                    hovertemplate="%{y:,.2f} $<extra></extra>")
    fig.add_scatter(x=x, y=fair, name="Fairer Wert", line=dict(color=COLORS["present"], width=1.5, shape="hv"),
                    customdata=list(range(len(rows))) + ([len(rows) - 1] if prices else []),
                    hovertemplate="%{y:,.2f} $<extra>Fairer Wert</extra>")
    fig.add_scatter(x=[p["date"] for p in prices], y=[p["close"] for p in prices], name="Aktienkurs",
                    line=dict(color=COLORS["highlight"], width=2), hovertemplate="%{x|%d.%m.%Y}: %{y:,.2f} $<extra>Kurs</extra>")
    style(fig, 460, legend=dict(orientation="h", y=1.12), margin=dict(l=10, r=10, t=50, b=10),
          yaxis=dict(title="$ je Aktie", rangemode="tozero"))
    fig.update_xaxes(rangeselector=ZOOM)
    return fig


def backtest_chart(points: list[dict]) -> go.Figure:
    """Grafik I: Modellurteil am Stichtag (links/rechts) gegen die Mehrrendite der Aktie gegenüber dem S&P 500 im
    Jahr danach (oben/unten)."""
    fig = go.Figure()
    for hit, name, color in [(True, "Richtung lag richtig", COLORS["plus"]), (False, "Richtung lag falsch", COLORS["minus"])]:
        group = [p for p in points if ((p["model"] > 0) == (p["excess"] > 0)) == hit]
        fig.add_scatter(x=[p["model"] * 100 for p in group], y=[p["excess"] * 100 for p in group], mode="markers",
                        text=[f"{p['date']:%d.%m.%Y}" for p in group], name=f"{name} ({len(group)})",
                        customdata=[[p["next_year"] * 100, p["market"] * 100] for p in group],
                        marker=dict(size=11, color=color, line=dict(color="white", width=0.5)),
                        hovertemplate="Stichtag %{text}<br>Modell: Wert %{x:+.0f} % ggü. Kurs<br>"
                                      "1 Jahr später: Aktie %{customdata[0]:+.0f} %, S&P 500 %{customdata[1]:+.0f} %"
                                      "<br>Unterschied: %{y:+.0f} %-Punkte<extra></extra>")
    fig.add_vline(x=0, line=dict(color="#8FA8C8"))
    fig.add_hline(y=0, line=dict(color="#8FA8C8"))
    for x, y, xa, ya, text in [(1, 1, "right", "top", "Modell: günstig · besser als der Markt ✓"),
                               (0, 1, "left", "top", "Modell: teuer · besser als der Markt ✗"),
                               (1, 0, "right", "bottom", "Modell: günstig · schlechter als der Markt ✗"),
                               (0, 0, "left", "bottom", "Modell: teuer · schlechter als der Markt ✓")]:
        fig.add_annotation(x=x, y=y, xref="paper", yref="paper", xanchor=xa, yanchor=ya, text=text, showarrow=False,
                           font=dict(color="#8FA8C8", size=12))
    return style(fig, 440, xaxis=dict(title="Modell am Stichtag: fairer Wert über (+) bzw. unter (−) dem Kurs",
                                      ticksuffix=" %", zeroline=False),
                 yaxis=dict(title="Aktie minus S&P 500 im Jahr danach", ticksuffix=" %-Pkt.", zeroline=False),
                 legend=dict(orientation="h", y=1.12), margin=dict(l=10, r=10, t=50, b=10))


# =========================================================================== Seite „Branche“ (H)


def peer_scatter(peers: list[dict], focus: str, highlight: list[str], labels: tuple[str, str]) -> go.Figure:
    """Grafik H: jedes Unternehmen ein Punkt, gestrichelt der Median der Branche. focus = bewertetes Unternehmen."""
    shown = [p for p in peers if p["x"] is not None and p["y"] is not None]
    xs, ys = sorted(p["x"] for p in shown), sorted(p["y"] for p in shown)
    med_x, med_y = statistics.median(xs), statistics.median(ys)
    # Achsen auf den Bereich der mittleren 90 % begrenzen, damit einzelne Ausreißer das Bild nicht zusammenstauchen
    lo = lambda v: v[int(len(v) * 0.05)]
    hi = lambda v: v[int(len(v) * 0.95) - 1]
    marked = [p for p in shown if p["ticker"] in (focus, *highlight)]
    x_lo, x_hi = min([lo(xs)] + [p["x"] for p in marked]), max([hi(xs)] + [p["x"] for p in marked])
    y_lo, y_hi = min([lo(ys)] + [p["y"] for p in marked]), max([hi(ys)] + [p["y"] for p in marked])
    pad_x, pad_y = (x_hi - x_lo) * 0.25, (y_hi - y_lo) * 0.25
    fig = go.Figure()
    fig.add_scatter(x=[p["x"] * 100 for p in shown], y=[p["y"] * 100 for p in shown], mode="markers",
                    text=[p["ticker"] for p in shown], customdata=[p["ticker"] for p in shown],
                    hovertext=[p["name"] for p in shown], name="Unternehmen der Branche",
                    marker=dict(size=9, color="#2A4466", line=dict(color=COLORS["cashflow"], width=1)),
                    hovertemplate="<b>%{text}</b> %{hovertext}<br>" + labels[0] + ": %{x:.1f} %<br>" + labels[1]
                                  + ": %{y:.1f} %<extra>klicken öffnet die Bewertung</extra>")
    palette = [COLORS["terminal"], COLORS["plus"], COLORS["minus"], "#5DCAA5", "#ED93B1"]
    for i, ticker in enumerate([focus] + [t for t in highlight if t != focus]):
        p = next((p for p in shown if p["ticker"] == ticker), None)
        if p is None:
            continue
        color = COLORS["highlight"] if ticker == focus else palette[i % len(palette)]
        fig.add_scatter(x=[p["x"] * 100], y=[p["y"] * 100], mode="markers+text", text=[f"<b>{ticker}</b>"],
                        customdata=[ticker], textposition="top center", textfont=dict(color=color), showlegend=False,
                        marker=dict(size=16, color=color, line=dict(color="white", width=1)),
                        hovertemplate=f"<b>{ticker}</b> {p['name']}<extra></extra>")
    fig.add_vline(x=med_x * 100, line=dict(color="#8FA8C8", dash="dash"))
    fig.add_hline(y=med_y * 100, line=dict(color="#8FA8C8", dash="dash"))
    fig.add_annotation(x=1, y=1, xref="paper", yref="paper", xanchor="right", yanchor="top", showarrow=False,
                       text="besser als der Median in beidem", font=dict(color=COLORS["plus"]))
    return style(fig, 480, showlegend=False,
                xaxis=dict(title=labels[0], ticksuffix=" %", range=[(x_lo - pad_x) * 100, (x_hi + pad_x) * 100]),
                yaxis=dict(title=labels[1], ticksuffix=" %", range=[(y_lo - pad_y) * 100, (y_hi + pad_y) * 100]))


def peer_position(peers: list[dict], tickers: list[str], rows: list[tuple[str, str, bool]]) -> go.Figure:
    """Grafik: Platz in der Branche je Kennzahl als Perzentil (0 = schlechtestes, 100 = bestes Unternehmen).
    Gleiche Skala für alle Kennzahlen; bei der FK-Quote ist weniger besser, die Richtung wird deshalb gedreht.
    rows: (Schlüssel, Bezeichnung, höher ist besser)."""
    fig = go.Figure()
    labels = [label for _, label, _ in rows]
    for label in labels:                                  # graue Schiene von 0 bis 100 je Kennzahl
        fig.add_scatter(x=[0, 100], y=[label, label], mode="lines", hoverinfo="skip",
                        line=dict(color=COLORS["grid"], width=10), showlegend=False)
    fig.add_vline(x=50, line=dict(color="#8FA8C8", dash="dash"))
    fig.add_annotation(x=50, y=1, yref="paper", yanchor="bottom", showarrow=False, text="Median",
                       font=dict(color="#8FA8C8", size=12))
    palette = [COLORS["highlight"], COLORS["terminal"], COLORS["plus"], "#5DCAA5", "#ED93B1"]
    for i, ticker in enumerate(tickers):
        me = next((p for p in peers if p["ticker"] == ticker), None)
        if me is None:
            continue
        xs, ys, texts = [], [], []
        for key, label, high_is_good in rows:
            values = [p[key] for p in peers if p.get(key) is not None]
            if me.get(key) is None or len(values) < 2:
                continue
            below = sum(v < me[key] for v in values) / (len(values) - 1) * 100
            xs.append(below if high_is_good else 100 - below)
            ys.append(label)
            texts.append(f"{de(me[key] * 100, 1)} %")
        fig.add_scatter(x=xs, y=ys, mode="markers+text", name=ticker, text=texts,
                        textposition="top center", textfont=dict(color=palette[i % len(palette)], size=11),
                        marker=dict(size=16 if i == 0 else 12, color=palette[i % len(palette)],
                                    line=dict(color="white", width=1)),
                        hovertemplate=f"<b>{ticker}</b> %{{y}}: %{{text}}<br>besser als %{{x:.0f}} % der Branche<extra></extra>")
    return style(fig, 110 + 60 * len(rows), legend=dict(orientation="h", y=1.22),
                 xaxis=dict(range=[-3, 103], tickvals=[0, 25, 50, 75, 100], ticksuffix=" %",
                            title="Besser als … % der Branche (rechts = besser)"),
                 yaxis=dict(categoryorder="array", categoryarray=list(reversed(labels))),
                 margin=dict(l=10, r=10, t=70, b=10))


# --------------------------------------------------------------------------- Investment-Check


def mark(fig: go.Figure, marks: dict[str, str], tops: dict[str, float], row: int | None = None,
         inside: bool = False) -> None:
    """Nummer eines Ausreißer-Kastens (①, ②, …) über die Säule bzw. den Punkt des Jahres schreiben
    (inside=True: unten in die Säule, wenn darüber eine Linie verläuft).
    marks: Jahr -> Nummer, tops: Jahr -> Höhe des höchsten Elements an dieser Stelle."""
    order = list(tops)                     # Kategorie-Achse: Position statt Text, sonst liest Plotly "2018" als Zahl
    for label, number in marks.items():
        if label in tops:
            in_bar = inside and tops[label] > 0          # negative Säule: Nummer über die Nulllinie
            fig.add_annotation(x=order.index(label), y=0 if inside else tops[label], text=f"<b>{number}</b>",
                               showarrow=False, yshift=18 if inside else 34,
                               font=dict(color="#0B1628" if in_bar else COLORS["highlight"], size=20),
                               row=row, col=1 if row else None)


def growth_bars(years: list[dict], cash_name: str, financial: bool = False,
                marks: dict[str, str] | None = None) -> go.Figure:
    """Grafik 2: Umsatz und Cashflow je Geschäftsjahr – zwei Reihen übereinander, jede mit eigener Skala.
    Linien (rechte Achse): oben das Umsatzwachstum zum Vorjahr, unten der Anteil des Cashflows am Umsatz.
    Beim Cashflow bewusst keine Wachstumsrate: Bei negativem oder sehr kleinem Vorjahr ergäbe sie irreführende
    Werte (von −10 auf +5 wären −150 %). Die TTM-Säule überlappt mit dem letzten Geschäftsjahr und bekommt
    deshalb kein Wachstum, wohl aber einen Anteil am Umsatz."""
    labels = [y["label"] for y in years]
    margin_name = "Nettomarge" if financial else "Anteil am Umsatz"
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.14,
                        specs=[[{"secondary_y": True}], [{"secondary_y": True}]],
                        subplot_titles=("Umsatz · Linie: Veränderung zum Vorjahr",
                                        f"{cash_name} · Linie: {margin_name}"))
    growth = [None] + [y["revenue"] / p["revenue"] - 1 if p["revenue"] and not y["label"].startswith("TTM") else None
                       for p, y in zip(years, years[1:])]
    margin = [y["cash"] / y["revenue"] if y["cash"] is not None and y["revenue"] else None for y in years]
    tops = {}
    for row, key, color, line, line_name in [(1, "revenue", COLORS["present"], growth, "Veränderung zum Vorjahr"),
                                             (2, "cash", COLORS["plus"], margin, margin_name)]:
        values = [None if y[key] is None else y[key] / 1e9 for y in years]
        known = [v for v in values if v is not None] or [1]
        fig.add_bar(x=labels, y=values, marker_color=color, text=[de(v) if v is not None else "" for v in values],
                    textposition="outside", hovertemplate="%{x}: %{y:,.1f} Mrd. $<extra></extra>",
                    row=row, col=1, secondary_y=False)
        fig.add_scatter(x=labels, y=[None if v is None else v * 100 for v in line], name=line_name,
                        mode="lines+markers", line=dict(color=COLORS["highlight"], width=2), marker=dict(size=7),
                        connectgaps=False, hovertemplate="%{x}: %{y:.1f} %<extra>" + line_name + "</extra>",
                        row=row, col=1, secondary_y=True)
        bars = [min(0, *known) * 1.2, max(0, *known) * 1.3 or 1]
        shown = [v * 100 for v in line if v is not None] or [0]
        pad = (max(0, *shown) - min(0, *shown)) * 0.15 or 5
        lines = [min(0, *shown) - pad * (min(shown) < 0), max(0, *shown) + pad]
        # Nulllinien beider Achsen auf dieselbe Höhe legen, sonst steht 0 % neben z. B. −10 Mrd. $
        f_bars, f_lines = -bars[0] / bars[1], -lines[0] / lines[1]
        if f_bars > f_lines:
            lines[0] = -f_bars * lines[1]
        else:
            bars[0] = -f_lines * bars[1]
        fig.update_yaxes(title="Mrd. $", range=bars, row=row, col=1, secondary_y=False)
        step = next((d for d in (5, 10, 20, 25, 50, 100, 200, 500) if (lines[1] - lines[0]) / d <= 6), 1000)
        fig.update_yaxes(ticksuffix=" %", tick0=0, dtick=step, showgrid=False, zeroline=False, range=lines,
                         row=row, col=1, secondary_y=True)
        if row == 2:
            tops = {lab: max(v or 0, 0) for lab, v in zip(labels, values)}
    style(fig, 520, showlegend=False)
    fig.update_xaxes(type="category")
    fig.update_annotations(font=dict(color="#8FA8C8", size=13), x=0, xanchor="left")
    mark(fig, marks or {}, tops, row=2, inside=True)
    return fig


def returns_chart(years: list[dict], costs: list[float | None], financial: bool,
                  marks: dict[str, str] | None = None) -> go.Figure:
    """Grafik 3: Rendite gegen Kapitalkosten. Grüne Fläche = Abstand, also der Wert, den das Unternehmen schafft."""
    key, name = ("roe", "Eigenkapitalrendite (ROE)") if financial else ("roc", "Kapitalrendite (ROC)")
    cost_name = "Eigenkapitalkosten" if financial else "Kapitalkosten (WACC)"
    # nur Jahre mit Rendite und Kapitalkosten – sonst zieht die grüne Fläche eine schräge Kante zum ersten Kostenwert
    shown = [(y, c) for y, c in zip(years, costs) if y[key] is not None and c is not None]
    labels = [y["label"] for y, _ in shown]
    fig = go.Figure()
    fig.add_scatter(x=labels, y=[c * 100 for _, c in shown], name=cost_name,
                    mode="lines+markers", line=dict(color=COLORS["minus"], width=2, dash="dot"),
                    hovertemplate="%{x}: %{y:.1f} %<extra>" + cost_name + "</extra>")
    fig.add_scatter(x=labels, y=[y[key] * 100 for y, _ in shown], name=name, mode="lines+markers+text",
                    fill="tonexty", fillcolor="rgba(151,196,89,0.18)", line=dict(color=COLORS["plus"], width=3),
                    text=[f"{de(y[key] * 100)} %" for y, _ in shown], textposition="top center",
                    hovertemplate="%{x}: %{y:.1f} %<extra>" + name + "</extra>")
    if not financial:
        fig.add_scatter(x=labels, y=[None if y["ebit_margin"] is None else y["ebit_margin"] * 100 for y, _ in shown],
                        name="EBIT-Marge", mode="lines", line=dict(color="#8FA8C8", width=1.5),
                        hovertemplate="%{x}: %{y:.1f} %<extra>EBIT-Marge</extra>")
    style(fig, 400, yaxis=dict(ticksuffix=" %", rangemode="tozero"), xaxis=dict(type="category"))
    mark(fig, marks or {}, {y["label"]: y[key] * 100 for y, _ in shown})
    return fig


def solidity_chart(years: list[dict], marks: dict[str, str] | None = None) -> go.Figure:
    """Grafik 4: Kasse und Wertpapiere gegen Schulden zum Ende jedes Geschäftsjahres."""
    labels = [y["label"] for y in years]
    fig = go.Figure()
    fig.add_bar(x=labels, y=[y["cash_assets"] / 1e9 for y in years], name="Kasse & Wertpapiere",
                marker_color=COLORS["plus"], hovertemplate="%{x}: %{y:,.1f} Mrd. $<extra>Kasse & Wertpapiere</extra>")
    fig.add_bar(x=labels, y=[y["debt"] / 1e9 for y in years], name="Schulden", marker_color=COLORS["minus"],
                hovertemplate="%{x}: %{y:,.1f} Mrd. $<extra>Schulden</extra>")
    top = max(max(y["cash_assets"], y["debt"]) / 1e9 for y in years) if years else 1
    style(fig, 400, barmode="group", yaxis=dict(title="Mrd. $", range=[0, top * 1.2]), xaxis=dict(type="category"))
    mark(fig, marks or {}, {y["label"]: max(y["cash_assets"], y["debt"]) / 1e9 for y in years})
    return fig


def payout_chart(years: list[dict], cash_name: str, marks: dict[str, str] | None = None) -> go.Figure:
    """Grafik 5: Ausschüttung (Dividenden + Netto-Rückkäufe) gegen den Cashflow, aus dem sie bezahlt werden soll."""
    labels = [y["label"] for y in years]
    fig = go.Figure()
    fig.add_bar(x=labels, y=[y["dividends"] / 1e9 for y in years], name="Dividenden", marker_color=COLORS["highlight"],
                hovertemplate="%{x}: %{y:,.1f} Mrd. $<extra>Dividenden</extra>")
    fig.add_bar(x=labels, y=[y["buybacks"] / 1e9 for y in years], name="Aktienrückkäufe (netto)",
                marker_color=COLORS["terminal"], hovertemplate="%{x}: %{y:,.1f} Mrd. $<extra>Rückkäufe</extra>")
    fig.add_scatter(x=labels, y=[None if y["cash"] is None else y["cash"] / 1e9 for y in years], name=cash_name,
                    mode="lines+markers", line=dict(color=COLORS["plus"], width=3),
                    hovertemplate="%{x}: %{y:,.1f} Mrd. $<extra>" + cash_name + "</extra>")
    tops = {y["label"]: max(y["payout"], y["cash"] or 0) / 1e9 for y in years}
    style(fig, 400, barmode="stack", yaxis=dict(title="Mrd. $", range=[min(0, *[(y["cash"] or 0) / 1e9 for y in years])
                                                                       * 1.2, max(tops.values() or [1]) * 1.2]),
          xaxis=dict(type="category"))
    mark(fig, marks or {}, tops)
    return fig