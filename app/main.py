"""Streamlit-Einstieg. Start: streamlit run app/main.py"""

import sys
from pathlib import Path

# Streamlit startet diese Datei direkt; damit "import app...." funktioniert, muss der Projektordner
# (eine Ebene über app/) im Suchpfad stehen.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st  # noqa: E402

st.set_page_config(page_title="DCF-Dashboard", page_icon="📊", layout="wide")

pages = [
    st.Page("views/valuation.py", title="Bewertung", icon="💰", default=True),
    st.Page("views/calculation.py", title="Rechenweg", icon="🧮"),
    st.Page("views/history.py", title="Verlauf", icon="🕑"),
    st.Page("views/sector.py", title="Branche", icon="🏭"),
    st.Page("views/cashflow.py", title="Cashflow Statement", icon="📈"),
    st.Page("views/overview.py", title="Datenbestand", icon="🗄️"),
]
st.navigation(pages).run()