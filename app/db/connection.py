"""Verbindung zu MongoDB aufbauen und prüfen."""

from pymongo import MongoClient
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.config import Settings, load_settings


def get_database(settings: Settings) -> Database:
    # serverSelectionTimeoutMS: nach 3 Sekunden aufgeben statt 30 Sekunden zu hängen.
    # tz_aware: Datumswerte kommen mit Zeitzone (UTC) zurück.
    client = MongoClient(settings.mongo_uri, serverSelectionTimeoutMS=3000, tz_aware=True)
    return client[settings.db_name]


def ping(db: Database) -> tuple[bool, str]:
    """Prüft, ob die Datenbank erreichbar ist und die Anmeldung klappt."""
    try:
        db.command("ping")
        return True, "Verbindung ok"
    except PyMongoError as exc:
        return False, f"Keine Verbindung: {exc}"


# Dieser Block läuft nur, wenn die Datei direkt gestartet wird
# (python -m app.db.connection), nicht beim Importieren.
if __name__ == "__main__":
    database = get_database(load_settings())
    ok, message = ping(database)
    print(message)
    if ok:
        print("Collections:", database.list_collection_names())