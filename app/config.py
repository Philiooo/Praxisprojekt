"""Einstellungen aus Umgebungsvariablen (lokal aus .env, im Container von Docker Compose)."""

import os
from dataclasses import dataclass
from urllib.parse import quote_plus

from dotenv import load_dotenv

# Liest die .env-Datei ein. Bereits gesetzte Umgebungsvariablen haben Vorrang,
# deshalb gewinnen im Container die Werte aus der compose.yaml.
load_dotenv()


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    db_name: str
    user: str
    password: str

    @property
    def mongo_uri(self) -> str:
        # quote_plus maskiert Sonderzeichen im Passwort (z. B. @ oder :),
        # die sonst die Adresse kaputt machen würden.
        return (
            f"mongodb://{quote_plus(self.user)}:{quote_plus(self.password)}"
            f"@{self.host}:{self.port}/?authSource={self.db_name}"
        )


def load_settings() -> Settings:
    missing = [name for name in ("MONGO_APP_USER", "MONGO_APP_PASSWORD") if not os.getenv(name)]
    if missing:
        raise RuntimeError(f"Fehlende Einstellungen: {', '.join(missing)} – bitte in .env eintragen")
    return Settings(
        host=os.getenv("MONGO_HOST", "localhost"),
        port=int(os.getenv("MONGO_PORT", "27017")),
        db_name=os.getenv("MONGO_DB", "dcf_valuation_db"),
        user=os.environ["MONGO_APP_USER"],
        password=os.environ["MONGO_APP_PASSWORD"],
    )