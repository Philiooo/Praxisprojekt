"""Streamlit-Einstieg. Start: streamlit run app/main.py"""

import sys
from pathlib import Path

# Streamlit startet diese Datei direkt; damit "import app...." funktioniert, muss der Projektordner
# (eine Ebene über app/) im Suchpfad stehen.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st  # noqa: E402

st.set_page_config(page_title="DCF-Dashboard", page_icon="📊", layout="wide")

pages = [
    st.Page("views/check.py", title="Investment-Check", icon=":material/fact_check:", default=True),
    st.Page("views/screener.py", title="Bewertungsübersicht", icon=":material/table_view:"),
    #st.Page("views/valuation.py", title="Herleitung", icon=":material/insights:"),
    st.Page("views/calculation.py", title="Rechenweg", icon=":material/calculate:"),
    st.Page("views/sector.py", title="Branche", icon=":material/scatter_plot:"),
]
st.navigation(pages).run()