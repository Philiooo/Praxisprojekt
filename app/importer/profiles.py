"""Unternehmensprofile aus <TICKER>_Profile.json -> Collection companies (ein Dokument je Unternehmen)."""

import json
from datetime import datetime, timezone
from pathlib import Path

from pymongo.database import Database

from app.db.schema import COMPANIES


def import_profile_file(db: Database, path: Path, ticker: str, now: datetime | None = None) -> bool:
    """Speichert das Profil. Rückgabe: True = gespeichert, False = Datei leer."""
    now = now or datetime.now(timezone.utc)
    content = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(content, list):         # FMP liefert das Profil als Liste mit einem Eintrag
        content = content[0] if content else {}
    if not content:
        return False

    doc = {
        "ticker": ticker,
        "name": content.get("companyName"),
        "sector": content.get("sector") or None,      # leerer Text "" -> None
        "industry": content.get("industry") or None,
        "country": content.get("country") or None,
        "currency": content.get("currency"),
        "exchange": content.get("exchangeShortName") or content.get("exchange"),
        "source": {"provider": "Financial Modeling Prep", "file": path.name},
        "imported_at": now,
        "data": content,                              # vollständiges Profil unverändert
    }
    db[COMPANIES].replace_one({"ticker": ticker}, doc, upsert=True)
    return True