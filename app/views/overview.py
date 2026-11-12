"""Seite „Datenbestand“: Was liegt in der Datenbank?"""

import pandas as pd
import streamlit as st

from app.db.schema import (COMPANIES, COMPUTED_INPUTS, DCF_RESULTS, INDEX_CHANGES, MARKET_DATA, PRICES,
                           RAW_DATA, STATEMENTS)
from app.views import charts
from app.views.charts import de
from app.views.state import require_database

COLLECTIONS = [
    (COMPANIES, "Unternehmensprofile"),
    (STATEMENTS, "Quartalsberichte"),
    (PRICES, "Tageskurse"),
    (MARKET_DATA, "Zins, ERP, ICR-Tabellen"),
    (INDEX_CHANGES, "Änderungen S&P 500"),
    (RAW_DATA, "Bewertungen – Rohdaten"),
    (COMPUTED_INPUTS, "Bewertungen – Kennzahlen"),
    (DCF_RESULTS, "Bewertungen – Ergebnisse"),
]


@st.cache_data(ttl=600)
def counts() -> pd.DataFrame:
    db = require_database()
    rows = [(name, text, db[name].estimated_document_count()) for name, text in COLLECTIONS]
    return pd.DataFrame(rows, columns=["Collection", "Inhalt", "Dokumente"])


@st.cache_data(ttl=600)
def sectors() -> pd.DataFrame:
    """Unternehmen je Sektor – Aggregation direkt in MongoDB."""
    db = require_database()
    pipeline = [
        {"$group": {"_id": {"$ifNull": ["$sector", "(ohne Sektor)"]}, "Unternehmen": {"$sum": 1}}},
        {"$sort": {"Unternehmen": -1}},
    ]
    rows = list(db[COMPANIES].aggregate(pipeline))
    return pd.DataFrame(rows).rename(columns={"_id": "Sektor"})


st.title("Datenbestand")
require_database()
if st.button("Daten neu laden"):
    st.cache_data.clear()          # Zwischenspeicher leeren, z. B. nach einem neuen Import

table = counts()
table["Dokumente"] = table["Dokumente"].map(de)          # deutsches Zahlenformat (1.234 statt 1,234)
st.dataframe(table, hide_index=True, width="stretch")
st.subheader("Unternehmen je Sektor")
st.plotly_chart(charts.sector_counts(sectors()), width="stretch", config={"displaylogo": False})