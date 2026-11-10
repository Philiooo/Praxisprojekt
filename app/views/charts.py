"""Plotly-Diagramme für die Bewertungsseite. Jede Funktion bekommt fertige Zahlen und gibt eine Figur zurück."""

from datetime import date
import statistics

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from app.domain.valuation import SIGNAL_THRESHOLD, Valuation, terminal_value_without_growth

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


# --------------------------------------------------------------------------- Schritt 1


def result_bars(v: Valuation) -> go.Figure:
    fig = go.Figure(go.Bar(
        orientation="h", y=["Kurs an der Börse", "Fairer Wert (Modell)"], x=[v.market_price, v.intrinsic_value],
        marker_color=[COLORS["minus"] if v.market_price > v.intrinsic_value else COLORS["plus"], COLORS["present"]],
        text=[f"{de(v.market_price, 2)} $", f"{de(v.intrinsic_value, 2)} $"], textposition="outside",
        hovertemplate="%{y}: %{x:.2f} $<extra></extra>",
    ))
    return style(fig, 200, xaxis=dict(ticksuffix=" $", range=[0, max(v.market_price, v.intrinsic_value) * 1.2]))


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
    fig = go.Figure(go.Waterfall(
        x=[s["name"].replace(" ", "<br>", 1) for s in steps],
        y=[s["value"] / MIO if s["kind"] != "total" else 0 for s in steps],
        measure=[s["kind"] for s in steps],
        text=[("+" if s["value"] > 0 else "−") * (s["kind"] == "relative") + f"{de(abs(s['value']) / 1e9, 1)} Mrd."
            for s in steps], textposition="outside",
        increasing=dict(marker_color=COLORS["plus"]), decreasing=dict(marker_color=COLORS["minus"]),
        totals=dict(marker_color=COLORS["cashflow"]), connector=dict(line=dict(color="#5F7FA6", width=1, dash="dot")),
        hovertemplate="%{x}: %{y:,.0f} Mio. $<extra></extra>",
    ))
    top = max(s["value"] for s in steps) / MIO
    return style(fig, 360, yaxis=dict(title="Mio. $", range=[0, top * 1.15]), xaxis=dict(tickangle=0),
                 showlegend=False)


# --------------------------------------------------------------------------- Schritt 3 und 4


def projection_chart(v: Valuation, show: str, start_year: int) -> go.Figure:
    """show = 'cash_flow' (FCFF/FCFE) oder 'base' (Umsatz bzw. Jahresüberschuss)."""
    years = year_labels(v, start_year)
    fig = go.Figure()
    fig.add_bar(x=years, y=[getattr(p, show) / MIO for p in v.projection], name="Cashflow" if show == "cash_flow"
                else ("Umsatz" if v.path == "FCFF" else "Jahresüberschuss"),
                marker_color=COLORS["cashflow"], hovertemplate="%{x}<br>%{y:,.0f} Mio. $<extra></extra>")
    fig.add_scatter(x=years, y=[p.reinvestment_rate * 100 for p in v.projection], name="Reinvestitionsquote",
                    yaxis="y2", mode="lines+markers", line=dict(color=COLORS["terminal"], width=2),
                    hovertemplate="Reinvestitionsquote %{y:.1f} %<extra></extra>")
    return style(fig, 330, xaxis=dict(type="category"), yaxis=dict(title="Mio. $", rangemode="tozero"),
                 yaxis2=dict(overlaying="y", side="right", ticksuffix=" %", tickformat=".0f", showgrid=False))


def discount_chart(v: Valuation, start_year: int) -> go.Figure:
    years = year_labels(v, start_year)
    fig = go.Figure()
    fig.add_bar(x=years, y=[p.cash_flow / MIO for p in v.projection], name="Cashflow im Jahr",
                marker_color=COLORS["cashflow"], hovertemplate="Cashflow %{y:,.0f} Mio. $<extra></extra>")
    fig.add_bar(x=years, y=[p.present_value / MIO for p in v.projection], name="Wert heute",
                marker_color=COLORS["present"], hovertemplate="Wert heute %{y:,.0f} Mio. $<extra></extra>")
    return style(fig, 320, barmode="group", xaxis=dict(type="category"), yaxis=dict(title="Mio. $"))


# --------------------------------------------------------------------------- Schritt 5 und 6


def terminal_stack(v: Valuation) -> go.Figure:
    b, share = v.bridge, v.terminal["share_of_value"]
    fig = go.Figure()
    fig.add_bar(x=["Gesamtwert"], y=[b["pv_cash_flows"] / MIO], name="Jahre 1–10", marker_color=COLORS["present"],
                text=[f"Jahre 1–10<br>{de(b['pv_cash_flows'] / 1e9)} Mrd. $ ({de((1 - share) * 100)} %)"],
                textposition="inside", hovertemplate="Jahre 1–10: %{y:,.0f} Mio. $<extra></extra>")
    fig.add_bar(x=["Gesamtwert"], y=[b["pv_terminal"] / MIO], name="Terminal Value", marker_color=COLORS["terminal"],
                text=[f"Terminal Value<br>{de(b['pv_terminal'] / 1e9)} Mrd. $ ({de(share * 100)} %)"],
                textposition="inside", insidetextfont=dict(color="#26215C"),
                hovertemplate="Terminal Value: %{y:,.0f} Mio. $<extra></extra>")
    return style(fig, 300, barmode="stack", showlegend=False, yaxis=dict(title="Mio. $"))


def bridge_waterfall(v: Valuation) -> go.Figure:
    b = v.bridge
    if v.path == "FCFF":
        names = ["Jahre 1–10", "Terminal Value", "Unternehmenswert", "+ Kasse & Wertpapiere", "− Schulden",
                 "Eigenkapitalwert"]
        values = [b["pv_cash_flows"], b["pv_terminal"], 0, b["non_operating_assets"], -b["debt"], 0]
        kinds = ["relative", "relative", "total", "relative", "relative", "total"]
        labels = [b["pv_cash_flows"], b["pv_terminal"], b["enterprise_value"], b["non_operating_assets"], -b["debt"],
                  b["equity_value"]]
    else:   # FCFE führt direkt zum Eigenkapitalwert
        names = ["Jahre 1–10", "Terminal Value", "Eigenkapitalwert"]
        values = [b["pv_cash_flows"], b["pv_terminal"], 0]
        kinds = ["relative", "relative", "total"]
        labels = [b["pv_cash_flows"], b["pv_terminal"], b["equity_value"]]
    fig = go.Figure(go.Waterfall(
        x=names, y=[x / MIO for x in values], measure=kinds, text=[f"{de(x / 1e9)} Mrd." for x in labels],
        textposition="outside", increasing=dict(marker_color=COLORS["present"]),
        decreasing=dict(marker_color=COLORS["minus"]), totals=dict(marker_color=COLORS["cashflow"]),
        connector=dict(line=dict(color=COLORS["grid"])), hovertemplate="%{x}: %{y:,.0f} Mio. $<extra></extra>",
    ))
    top = max(b["equity_value"], b.get("enterprise_value", 0) + b.get("non_operating_assets", 0)) / MIO
    fig.add_annotation(x=names[-1], y=b["equity_value"] / MIO, yshift=45, xanchor="right", showarrow=False,
                       text=f"÷ {de(b['diluted_shares'] / 1e9, 2)} Mrd. Aktien = <b>{de(v.intrinsic_value, 2)} $</b>")
    return style(fig, 360, showlegend=False, yaxis=dict(title="Mio. $", range=[0, top * 1.2]), xaxis=dict(tickangle=0))


# --------------------------------------------------------------------------- Schritt 7


def above_risk_free(grid: dict, risk_free: float) -> list[bool]:
    """Spalten der Sensitivitätstabelle, deren Dauerwachstum über dem risikolosen Zins liegt (verletzt Regel 3.18)."""
    return [g > risk_free + 1e-9 for g in grid["growth_rates"]]


def sensitivity_heatmap(grid: dict, price: float, risk_free: float) -> go.Figure:
    values = grid["values"]
    invalid = above_risk_free(grid, risk_free)
    text = [[f"{de(v, 2)} $" if v is not None else "–" for v in row] for row in values]
    fig = go.Figure(go.Heatmap(
        x=[f"{de(g * 100, 2)} %" + (" (> Zins)" if bad else "") for g, bad in zip(grid["growth_rates"], invalid)],
        y=[f"{de(w * 100, 2)} %" for w in grid["discount_rates"]],
        z=values, text=text, texttemplate="%{text}", showscale=False,
        colorscale=[[0, "#0F2A4A"], [0.5, "#185FA5"], [1, "#85B7EB"]],
        hovertemplate="Diskontierungssatz %{y} · Dauerwachstum %{x}<br>Fairer Wert %{text}<extra></extra>",
    ))
    # Zellen über dem Kurs grün umranden, Basisfall weiß
    shapes = [dict(type="rect", x0=1.5, x1=2.5, y0=1.5, y1=2.5, line=dict(color="white", width=2))]
    for i, row in enumerate(values):
        for j, v in enumerate(row):
            if v is not None and v > price:
                                shapes.append(dict(type="rect", x0=j - 0.5, x1=j + 0.5, y0=i - 0.5, y1=i + 0.5,
                                   line=dict(color=COLORS["plus"], width=2)))
    for j, bad in enumerate(invalid):             # Spalten über dem Zins abdunkeln: nur zur Information
        if bad:
            shapes.append(dict(type="rect", x0=j - 0.5, x1=j + 0.5, y0=-0.5, y1=len(values) - 0.5,
                               fillcolor="rgba(11,22,38,0.6)", line=dict(width=0)))
    return style(fig, 340, shapes=shapes, xaxis=dict(title="Dauerwachstum (g stabil)", type="category"),
                 yaxis=dict(title="Diskontierungssatz", type="category", autorange="reversed"))


# =========================================================================== Neue Grafiken (Bewertungsseite)


def signed(x: float, digits: int = 1) -> str:
    """Prozent mit Vorzeichen: 0.061 -> '+6,1 %', -0.061 -> '−6,1 %'."""
    return f"{'+' if x >= 0 else '−'}{de(abs(x) * 100, digits)} %"


def gauge(v: Valuation) -> go.Figure:
    """Tacho: Abweichung des fairen Werts vom Kurs (WI-Definition, Tab. 6.3). Rechts/grün = unterbewertet."""
    deviation = v.difference_percent * 100
    needle = max(-49.5, min(49.5, deviation))        # Zeiger bleibt auch bei extremen Werten auf der Skala
    limit = SIGNAL_THRESHOLD * 100
    fig = go.Figure(go.Indicator(
        mode="gauge", value=needle, title=dict(text="Fairer Wert gegenüber Kurs", font=dict(size=15)),
        gauge=dict(axis=dict(range=[-50, 50], ticksuffix=" %", tickvals=[-40, -limit, 0, limit, 40]),
                   bar=dict(color="rgba(0,0,0,0)", thickness=0), bgcolor="rgba(0,0,0,0)", borderwidth=0,
                   threshold=dict(line=dict(color="white", width=6), thickness=1, value=needle),
                   steps=[dict(range=[-50, -limit], color="#A32D2D"), dict(range=[-limit, 0], color="#A35A5A"),
                          dict(range=[0, limit], color="#5A8A2E"), dict(range=[limit, 50], color="#3B6D11")])))
    fig.add_annotation(x=0.5, y=0.1, xref="paper", yref="paper", showarrow=False,
                       text=f"<b>{signed(v.difference_percent)}</b>", font=dict(size=40))
    fig.add_annotation(x=0.5, y=-0.08, xref="paper", yref="paper", yanchor="top", showarrow=False,
                       text=v.investment_signal)
    for x, anchor, text in [(0, "left", "deutlich<br>überbewertet"), (1, "right", "deutlich<br>unterbewertet")]:
        fig.add_annotation(x=x, y=-0.08, xref="paper", yref="paper", xanchor=anchor, yanchor="top", showarrow=False,
                           text=text, font=dict(color="#8FA8C8", size=12))
    return style(fig, 330, margin=dict(l=20, r=20, t=50, b=60))


def scenario_rows(grid: dict, discount_name: str) -> list[tuple[str, float, str]]:
    """Fünf Szenarien aus der Sensitivitätstabelle (Mitte = Basisfall, je ein Schritt in eine Richtung)."""
    val = grid["values"]
    rows = [(f"{discount_name} −1 %-Punkt", val[1][2], ""), ("Dauerwachstum +0,5 %-Punkt", val[2][3], ""),
            ("Basis (Modell)", val[2][2], ""), ("Dauerwachstum −0,5 %-Punkt", val[2][1], ""),
            (f"{discount_name} +1 %-Punkt", val[3][2], "")]
    return [r for r in rows if r[1] is not None]


def scenarios(rows: list[tuple[str, float, str]], price: float) -> go.Figure:
    fig = go.Figure()
    for name, value, why in rows:
        change = value / price - 1
        color = COLORS["plus"] if change >= 0 else COLORS["minus"]
        fig.add_scatter(x=[price, value], y=[name, name], mode="lines", line=dict(color=color, width=6),
                        hoverinfo="skip", showlegend=False)
        fig.add_scatter(x=[value], y=[name], mode="markers+text", showlegend=False,
                        marker=dict(size=16, color=color, symbol="diamond" if name.startswith("Basis") else "circle"),
                        text=[f"  {de(value)} $ ({signed(change, 0)})  "],
                        textposition="middle right" if change >= 0 else "middle left",
                        hovertemplate=f"{name}: {de(value, 2)} $<extra></extra>")
    lo, hi = min([price] + [r[1] for r in rows]), max([price] + [r[1] for r in rows])
    fig.add_vline(x=price, line=dict(color=COLORS["highlight"], dash="dash", width=2))
    fig.add_annotation(x=price, y=1.08, yref="paper", showarrow=False, text=f"Kurs heute {de(price, 2)} $",
                       font=dict(color=COLORS["highlight"]))
    return style(fig, 340, xaxis=dict(range=[lo - (hi - lo) * 0.9 - 1, hi + (hi - lo) * 0.9 + 1], ticksuffix=" $",
                                      title="Fairer Wert je Aktie"),
                 yaxis=dict(categoryorder="array", categoryarray=[r[0] for r in reversed(rows)]))


def sankey_positions(columns: list[int], links: list[tuple]) -> tuple[list[float], list[float]]:
    """Feste Knotenpositionen: Spalten von links nach rechts, in jeder Spalte die Knoten in der Reihenfolge,
    in der sie angelegt wurden (sonst sortiert Plotly z. B. die Jahre durcheinander)."""
    size = [0.0] * len(columns)
    for source, target, value, _ in links:          # Knotengröße = größere Summe aus Zu- und Abfluss
        size[target] += value
    out = [0.0] * len(columns)
    for source, target, value, _ in links:
        out[source] += value
    size = [max(a, b) for a, b in zip(size, out)]
    last = max(columns)
    x_pos = [0.001 + 0.998 * c / last for c in columns]
    y_pos = [0.0] * len(columns)
    for c in range(last + 1):
        members = [i for i, col in enumerate(columns) if col == c]
        total = sum(size[i] for i in members)
        gap = 0.02                                   # Abstand zwischen Knoten (Anteil der Höhe)
        scale = (1 - gap * (len(members) - 1)) / total
        top = 0.0
        for i in members:
            height = size[i] * scale
            y_pos[i] = min(0.999, max(0.001, top + height / 2))     # Plotly erwartet die Mitte des Knotens
            top += height + gap
    return x_pos, y_pos


def value_sankey(v: Valuation, x, start_year: int) -> go.Figure:
    """Geldfluss in 4 Stufen: woher genau → drei Quellen → Gesamtwert → wem gehört er."""
    b, t = v.bridge, v.terminal
    bn = lambda value: f"{de(value / 1e9, 1)} Mrd. $"
    labels, colors, links, columns = [], [], [], []      # columns: Spalte jedes Knotens (0 = ganz links)

    def node(label, color, column):
        labels.append(label)
        colors.append(color)
        columns.append(column)
        return len(labels) - 1

    def link(source, target, value, color):
        links.append((source, target, value / 1e9, color))

    blue, lilac, green = "rgba(55,138,221,0.35)", "rgba(175,169,236,0.35)", "rgba(151,196,89,0.35)"
    # Stufe 2: die drei Quellen
    years_node = node(f"Cashflows {start_year + 1}–{start_year + 10}<br>{bn(b['pv_cash_flows'])}", COLORS["present"], 1)
    tv_node = node(f"Terminal Value<br>{bn(b['pv_terminal'])}", COLORS["terminal"], 1)
    # Stufe 1: woher genau
    for p in v.projection:
        link(node(f"{start_year + p.year}: {bn(p.present_value)}", COLORS["present"], 0), years_node, p.present_value, blue)
    no_growth = terminal_value_without_growth(v)        # ewige Rente ohne Wachstum und ohne Reinvestition
    if 0 < no_growth < t["present_value"]:
        link(node(f"Cashflow ab {start_year + 11} ohne Wachstum<br>{bn(no_growth)}", COLORS["terminal"], 0),
             tv_node, no_growth, lilac)
        link(node(f"Zusatzwert durch {de(t['growth'] * 100, 2)} % Dauerwachstum<br>{bn(t['present_value'] - no_growth)}",
                  "#CECBF6", 0), tv_node, t["present_value"] - no_growth, lilac)
    owners = (f"Aktionäre: {bn(b['equity_value'])}<br>÷ {de(b['diluted_shares'] / 1e9, 2)} Mrd. Aktien = "
              f"<b>{de(v.intrinsic_value, 2)} $ je Aktie</b>")
    if v.path == "FCFF":
        cash_node = node(f"Kasse & Wertpapiere<br>{bn(b['non_operating_assets'])}", COLORS["plus"], 1)
        for name, value in [("Bargeld", x.cash), ("Kurzfristige Wertpapiere", x.short_term_investments),
                            ("Langfristige Wertpapiere", x.long_term_investments)]:
            if value > 0:
                link(node(f"{name}: {bn(value)}", COLORS["plus"], 0), cash_node, value, green)
        total = node(f"Unternehmen gesamt<br>{bn(b['enterprise_value'] + b['non_operating_assets'])}", COLORS["cashflow"], 2)
        link(years_node, total, b["pv_cash_flows"], blue)
        link(tv_node, total, b["pv_terminal"], lilac)
        link(cash_node, total, b["non_operating_assets"], green)
        link(total, node(owners, COLORS["highlight"], 3), b["equity_value"], "rgba(250,199,117,0.3)")
        if b["debt"] > 0:
            link(total, node(f"Schulden<br>{bn(b['debt'])}", COLORS["minus"], 3), b["debt"], "rgba(240,149,149,0.4)")
    else:                                   # FCFE: die Abzinsung ergibt direkt den Wert für die Aktionäre
        holders = node(owners, COLORS["highlight"], 2)
        link(years_node, holders, b["pv_cash_flows"], blue)
        link(tv_node, holders, b["pv_terminal"], lilac)
    src, tgt, val, col = zip(*links)
    x_pos, y_pos = sankey_positions(columns, links)
    fig = go.Figure(go.Sankey(
        arrangement="fixed", valueformat=",.1f", valuesuffix=" Mrd. $",
        node=dict(label=labels, color=colors, pad=12, thickness=18, line=dict(width=0), x=x_pos, y=y_pos),
        link=dict(source=src, target=tgt, value=val, color=col)))
    heads = ["Woher genau?", "Die Quellen", "Gesamtwert", "Wem gehört er?"] if v.path == "FCFF" else \
            ["Woher genau?", "Die Quellen", "Wem gehört er?"]
    for i, text in enumerate(heads):
        pos = i / (len(heads) - 1)
        fig.add_annotation(x=pos, y=1.06, xref="paper", yref="paper", showarrow=False, text=f"<b>{text}</b>",
                           xanchor="left" if pos == 0 else ("right" if pos == 1 else "center"),
                           font=dict(color=COLORS["cashflow"], size=14))
    return style(fig, 760, margin=dict(l=10, r=10, t=45, b=10))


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
                    name=f"Zum Vergleich: nur Dauerwachstum ({de(g_stable * 100, 2)} % p. a.)",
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


def history_lines(rows: list[dict], prices: list[dict], notes: list[tuple[int, str]] = ()) -> go.Figure:
    """Grafik A: fairer Wert je Stichtag und Aktienkurs, darunter der Abstand als Balken (Kurs gegenüber Wert).
    notes: (Zeilennummer, Text) – Beschriftungen an besonderen Punkten (z. B. Höchstwert, stärkster Rückgang)."""
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.72, 0.28], vertical_spacing=0.05)
    fig.add_scatter(x=[p["date"] for p in prices], y=[p["close"] for p in prices], name="Aktienkurs",
                    line=dict(color=COLORS["highlight"], width=1.8), hovertemplate="%{x|%d.%m.%Y}: %{y:,.2f} $<extra>Kurs</extra>",
                    row=1, col=1)
    fig.add_scatter(x=[r["date"] for r in rows], y=[r["fair_value"] for r in rows], name="Fairer Wert (DCF, je Quartal)",
                    mode="lines+markers", line=dict(color=COLORS["present"], width=3, shape="hv"), marker=dict(size=8),
                    customdata=list(range(len(rows))),
                    hovertemplate="%{x|%d.%m.%Y}: %{y:,.2f} $<extra>Fairer Wert – klicken für Details</extra>",
                    row=1, col=1)
    deviations = [(r["fair_value"] / r["price"] - 1) * 100 for r in rows]      # WI-Definition wie im Tacho
    fig.add_bar(x=[r["date"] for r in rows], y=[max(-100, min(200, d)) for d in deviations],
                marker_color=[COLORS["plus"] if d >= 0 else COLORS["minus"] for d in deviations], showlegend=False,
                customdata=list(range(len(rows))), hovertemplate="%{x|%d.%m.%Y}: Wert %{y:+.0f} % ggü. Kurs<extra></extra>",
                row=2, col=1)
    for number, (index, text) in enumerate(notes):
        r = rows[index]
        fig.add_annotation(x=r["date"], y=r["fair_value"], text=text, showarrow=True, arrowcolor="#8FA8C8",
                           ax=-70 if number == 0 else 60, ay=-35 if number == 0 else 45, font=dict(size=12),
                           bgcolor="rgba(11,22,38,0.85)", row=1, col=1)
    style(fig, 560, legend=dict(orientation="h", y=1.1), margin=dict(l=10, r=10, t=50, b=10))
    fig.update_xaxes(rangeselector=ZOOM, row=1, col=1)
    fig.update_yaxes(title="$ je Aktie", row=1, col=1)
    fig.update_yaxes(title="Wert ggü. Kurs", ticksuffix=" %", row=2, col=1)
    return fig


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
    """Grafik I: Modellurteil am Stichtag (links/rechts) gegen Kursentwicklung im Jahr danach (oben/unten)."""
    fig = go.Figure()
    fig.add_scatter(x=[p["model"] * 100 for p in points], y=[p["next_year"] * 100 for p in points], mode="markers",
                    text=[f"{p['date']:%d.%m.%Y}" for p in points], showlegend=False,
                    marker=dict(size=11, color=[COLORS["plus"] if p["next_year"] > 0 else COLORS["minus"] for p in points],
                                line=dict(color="white", width=0.5)),
                    hovertemplate="Stichtag %{text}<br>Modell: Wert %{x:+.0f} % ggü. Kurs<br>"
                                  "Kurs 1 Jahr später: %{y:+.0f} %<extra></extra>")
    fig.add_vline(x=0, line=dict(color="#8FA8C8"))
    fig.add_hline(y=0, line=dict(color="#8FA8C8"))
    for x, y, xa, ya, text in [(1, 1, "right", "top", "Modell: günstig · Kurs stieg ✓"),
                               (0, 1, "left", "top", "Modell: teuer · Kurs stieg ✗"),
                               (1, 0, "right", "bottom", "Modell: günstig · Kurs fiel ✗"),
                               (0, 0, "left", "bottom", "Modell: teuer · Kurs fiel ✓")]:
        fig.add_annotation(x=x, y=y, xref="paper", yref="paper", xanchor=xa, yanchor=ya, text=text, showarrow=False,
                           font=dict(color="#8FA8C8", size=12))
    return style(fig, 420, xaxis=dict(title="Modell am Stichtag: fairer Wert über (+) bzw. unter (−) dem Kurs",
                                      ticksuffix=" %", zeroline=False),
                 yaxis=dict(title="Kursänderung im Jahr danach", ticksuffix=" %", zeroline=False))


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