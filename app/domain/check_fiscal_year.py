"""Prüft die Jahreswerte an Apple GJ 2024 gegen WI-Projekt Tab. 7.1: python -m app.domain.check_fiscal_year"""

from datetime import datetime, timezone

from app.config import load_settings
from app.db.connection import get_database
from app.db.repository import get_last_quarters, get_quarters_of_year
from app.domain.fiscal_year import fiscal_year, trailing_twelve_months

# Werte aus WI-Projekt Tab. 7.1 in Mio. USD (Apple, Stichtag 16.10.2024)
EXPECTED = [
    ("income_statement", "revenue", 391_035),
    ("income_statement", "operatingIncome", 123_216),
    ("income_statement", "incomeBeforeTax", 123_485),
    ("income_statement", "incomeTaxExpense", 29_749),
    ("cash_flow_statement", "capitalExpenditure", -9_447),
    ("cash_flow_statement", "depreciationAndAmortization", 11_445),
    ("balance_sheet", "totalDebt", 119_059),
    ("balance_sheet", "cashAndCashEquivalents", 29_943),
]

if __name__ == "__main__":
    db = get_database(load_settings())
    stichtag = datetime(2024, 10, 16, tzinfo=timezone.utc)
    for statement_type, field, expected in EXPECTED:
        year = fiscal_year(get_quarters_of_year(db, "AAPL", statement_type, 2024), 2024)
        ttm = trailing_twelve_months(get_last_quarters(db, "AAPL", statement_type, stichtag))
        value = year.values[field] / 1e6
        status = "ok" if round(value) == expected else "ABWEICHUNG"
        print(f"{field:<30} GJ {value:>10,.0f}  TTM {ttm.values[field] / 1e6:>10,.0f}  WI {expected:>10,}  {status}")
    print(f"\nTTM zum 16.10.2024 = {ttm.label}")