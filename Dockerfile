# Image der Streamlit-App
FROM python:3.14-slim

# Keine .pyc-Dateien, Ausgaben sofort ins Log, pip ohne Zwischenspeicher
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /code

# Erst nur die Abhängigkeiten: Diese Schicht wird neu gebaut, wenn sich requirements.txt ändert,
# nicht bei jeder Code-Änderung
COPY requirements.txt .
RUN pip install -r requirements.txt

# Dann der Code und die Streamlit-Einstellungen
COPY app ./app
COPY .streamlit ./.streamlit

# Nicht als root laufen
RUN useradd --create-home appuser
USER appuser

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health', timeout=4)"

CMD ["streamlit", "run", "app/main.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]