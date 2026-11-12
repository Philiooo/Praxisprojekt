"""Gemeinsame Helfer für alle Seiten: Datenbankverbindung und häufige Abfragen."""

from datetime import date, datetime, timezone

import streamlit as st
from pymongo.database import Database

from app.config import load_settings
from app.db.connection import get_database, ping
from app.db.schema import COMPANIES
from app.pipeline.check import yearly_figures
from app.pipeline.history import peer_metrics
from app.pipeline.inputs import cash_flow_history, collect_inputs, evaluate


@st.cache_resource
def database() -> Database:
    """Eine Verbindung für die ganze App – wird nur einmal aufgebaut (cache_resource)."""
    return get_database(load_settings())


def require_database() -> Database:
    """Verbindung holen; ist MongoDB nicht erreichbar, verständliche Meldung statt Absturz."""
    db = database()
    ok, message = ping(db)
    if not ok:
        st.error("Keine Verbindung zur Datenbank. Läuft der Container? (`docker compose up -d`)")
        st.caption(message)
        st.stop()
    return db


@st.cache_data(ttl=600)
def company_list() -> list[dict]:
    """Alle Unternehmen mit Profil, alphabetisch – 10 Minuten zwischengespeichert (cache_data)."""
    docs = database()[COMPANIES].find({}, {"_id": 0, "ticker": 1, "name": 1, "sector": 1}).sort("ticker", 1)
    return list(docs)


def as_stichtag(day: date) -> datetime:
    """Datum aus dem Eingabefeld -> Zeitpunkt in UTC, wie ihn die Datenbankabfragen erwarten."""
    return datetime(day.year, day.month, day.day, tzinfo=timezone.utc)


@st.cache_data(ttl=3600, show_spinner=False)
def compute(ticker: str, day: date, beta: float | None, ratio: float | None):
    """Rohdaten sammeln und bewerten – zwischengespeichert. Liegt hier (und nicht in einer Seite),
    weil Bewertung und Rechenweg dieselbe Bewertung brauchen."""
    collected = collect_inputs(database(), ticker, as_stichtag(day), beta, ratio)
    return collected, evaluate(collected)


@st.cache_data(ttl=3600, show_spinner=False)
def cash_history(ticker: str, day: date, path: str) -> list[dict]:
    """Free Cashflow (letzte 12 Monate) zu jedem Quartalsende der letzten 10 Jahre vor dem Stichtag."""
    return cash_flow_history(database(), ticker, as_stichtag(day), path)


@st.cache_data(ttl=3600, show_spinner=False)
def peers_of(sector: str, day: date) -> list[dict]:
    """Kennzahlen aller Peers – zwischengespeichert, weil dafür jedes Unternehmen einzeln geladen wird.
    Liegt hier, weil Investment-Check und Branche sie brauchen."""
    return peer_metrics(database(), sector, as_stichtag(day))


@st.cache_data(ttl=3600, show_spinner=False)
def years_of(ticker: str, day: date, financial: bool) -> list[dict]:
    """Kennzahlen je Geschäftsjahr (die letzten 10 am Stichtag bekannten) plus TTM für den Investment-Check."""
    return yearly_figures(database(), ticker, as_stichtag(day), financial)