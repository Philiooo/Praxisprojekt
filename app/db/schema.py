"""Collections und Indizes der Datenbank."""

from pymongo import ASCENDING, DESCENDING, IndexModel
from pymongo.database import Database

STATEMENTS = "statements"
COMPANIES = "companies"
PRICES = "prices"
MARKET_DATA = "market_data"
INDEX_CHANGES = "index_changes"
RAW_DATA = "raw_data"
COMPUTED_INPUTS = "computed_inputs"
DCF_RESULTS = "dcf_results"
INDEX_CHANGES = "index_changes"

# Diese vier Felder bestimmen eindeutig ein Quartal einer Berichtsart.
STATEMENT_KEY = ("ticker", "statement_type", "fiscal_year", "period")

INDEXES = {
    STATEMENTS: [
        IndexModel([(f, ASCENDING) for f in STATEMENT_KEY], unique=True, name="uniq_statement"),
        IndexModel([("ticker", ASCENDING), ("period_end", ASCENDING)], name="ticker_period_end"),
    ],
    COMPANIES: [IndexModel([("ticker", ASCENDING)], unique=True, name="uniq_ticker")],
    PRICES: [IndexModel([("ticker", ASCENDING), ("date", ASCENDING)], unique=True, name="uniq_price")],
    MARKET_DATA: [
        IndexModel([("series", ASCENDING), ("date", ASCENDING)], unique=True, name="uniq_series_date",
                   partialFilterExpression={"date": {"$exists": True}}),
        IndexModel([("series", ASCENDING), ("year", ASCENDING)], unique=True, name="uniq_series_year",
                   partialFilterExpression={"year": {"$exists": True}}),
    ],
    INDEX_CHANGES: [
        IndexModel([("added", ASCENDING), ("date", ASCENDING)], name="added_date"),
        IndexModel([("removed", ASCENDING), ("date", ASCENDING)], name="removed_date"),
    ],
        RAW_DATA: [IndexModel([("run_id", ASCENDING)], unique=True, name="uniq_run")],
    COMPUTED_INPUTS: [IndexModel([("run_id", ASCENDING)], unique=True, name="uniq_run")],
    DCF_RESULTS: [
        IndexModel([("run_id", ASCENDING)], unique=True, name="uniq_run"),
        IndexModel([("ticker", ASCENDING), ("created_at", DESCENDING)], name="ticker_created"),
    ],
}


def ensure_indexes(db: Database) -> None:
    """Legt fehlende Indizes an; vorhandene bleiben unverändert."""
    for collection, indexes in INDEXES.items():
        db[collection].create_indexes(indexes)