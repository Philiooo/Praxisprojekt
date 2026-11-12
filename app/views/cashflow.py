"""Seite „Cashflow Statement“: Kapitalflussrechnung je Geschäftsjahr (Summe der vier Quartale)."""

import pandas as pd
import streamlit as st

from app.db.repository import get_all_quarters
from app.domain.fiscal_year import all_fiscal_years
from app.views import charts
from app.views.charts import de
from app.views.state import company_list, require_database

FCF = "Free Cashflow laut FMP (OCF − CapEx)"     # nicht der FCFF der Bewertung
SHORT = {FCF: "Free CF (FMP)", "Investitionen in Sachanlagen (CapEx)": "CapEx"}   # kürzere Namen für die Kacheln

# Anzeigename -> mögliche FMP-Feldnamen (ältere und neuere FMP-Dateien benennen manche Felder anders)
LINES = {
    "Jahresüberschuss": ["netIncome"],
    "Abschreibungen": ["depreciationAndAmortization"],
    "Veränderung Working Capital": ["changeInWorkingCapital"],
    "Operativer Cashflow": ["operatingCashFlow", "netCashProvidedByOperatingActivities"],
    "Investitionen in Sachanlagen (CapEx)": ["capitalExpenditure", "investmentsInPropertyPlantAndEquipment"],
    "Cashflow aus Investitionstätigkeit": ["netCashUsedForInvestingActivites", "netCashProvidedByInvestingActivities"],
    "Dividenden": ["dividendsPaid", "commonDividendsPaid"],
    "Aktienrückkäufe": ["commonStockRepurchased"],
    "Cashflow aus Finanzierungstätigkeit": ["netCashUsedProvidedByFinancingActivities",
                                            "netCashProvidedByFinancingActivities"],
    "Veränderung der Liquidität": ["netChangeInCash"],
    FCF: ["freeCashFlow"],
}
AREAS = ["Operativer Cashflow", "Cashflow aus Investitionstätigkeit", "Cashflow aus Finanzierungstätigkeit"]


def pick(values: dict, names: list[str]):
    """Ersten vorhandenen Feldnamen nehmen."""
    return next((values[n] for n in names if values.get(n) is not None), None)


@st.cache_data(ttl=600)
def statement_table(ticker: str) -> tuple[pd.DataFrame, list[int]]:
    """Zeilen = Positionen, Spalten = Geschäftsjahre, Werte in Mio. USD."""
    quarters = get_all_quarters(require_database(), ticker, "cash_flow_statement")
    years, incomplete = all_fiscal_years(quarters)
    data = {}
    for year in years:
        label = year.label.removeprefix("GJ ")
        data[label] = {line: (v / 1e6 if (v := pick(year.values, names)) is not None else None)
                       for line, names in LINES.items()}
    return pd.DataFrame(data), incomplete


st.title("Cashflow Statement")
require_database()
companies = company_list()
labels = {c["ticker"]: f"{c['ticker']} – {c.get('name') or ''}" for c in companies}
default = list(labels).index("AAPL") if "AAPL" in labels else 0
ticker = st.selectbox("Unternehmen", list(labels), format_func=labels.get, index=default)

table, incomplete = statement_table(ticker)
if table.empty:
    st.warning("Für dieses Unternehmen gibt es kein vollständiges Geschäftsjahr.")
    st.stop()

all_years = list(table.columns)
first, last = st.select_slider("Geschäftsjahre", options=all_years,
                               value=(all_years[max(0, len(all_years) - 10)], all_years[-1]))
shown = table.loc[:, first:last]

# --- Kennzahlen des letzten gewählten Jahres mit Veränderung zum Vorjahr
current = shown.iloc[:, -1]
previous = shown.iloc[:, -2] if shown.shape[1] > 1 else None
cols = st.columns(4)
for col, line in zip(cols, ["Operativer Cashflow", "Investitionen in Sachanlagen (CapEx)",
                            FCF, "Jahresüberschuss"]):
    value = current[line]
    delta = None
    if previous is not None and pd.notna(previous[line]) and previous[line]:
        delta = f"{(value / previous[line] - 1):+.1%}".replace(".", ",")
    col.metric(f"{SHORT.get(line, line)} {shown.columns[-1]}",
               "–" if pd.isna(value) else f"{de(value / 1e3, 1)} Mrd. $", delta, border=True,
               delta_color="off" if line.startswith("Investitionen") else "normal")   # mehr CapEx: weder gut noch schlecht

# --- Diagramm und Tabelle
st.subheader("Woher kommt das Geld, wohin fließt es?")
st.caption("Zufluss nach oben, Abfluss nach unten. Die drei Bereiche zusammen ergeben die Veränderung der "
           "Liquidität (gelbe Linie).")
st.plotly_chart(charts.cashflow_areas(shown, AREAS, "Veränderung der Liquidität"), width="stretch",
                config={"displaylogo": False})
st.subheader("Kapitalflussrechnung (Mio. USD)")
st.dataframe(shown.style.format(lambda v: de(v), na_rep="–"), width="stretch")
st.download_button("Als CSV herunterladen", shown.to_csv(sep=";", decimal=",").encode("utf-8-sig"),
                   file_name=f"{ticker}_cashflow.csv", mime="text/csv")
st.caption("Geschäftsjahr = Summe der vier Quartale (FMP-Quartalsberichte). „Free Cashflow laut FMP“ = operativer "
           "Cashflow minus Investitionen in Sachanlagen. Die Bewertung rechnet mit dem FCFF (EBIT nach Steuern − "
           "Netto-Reinvestition), siehe Seite Rechenweg, Schritt 3 – die beiden Zahlen weichen deshalb voneinander ab.")
if incomplete:
    st.caption("Übersprungen wegen fehlender Quartale: " + ", ".join(map(str, incomplete)))