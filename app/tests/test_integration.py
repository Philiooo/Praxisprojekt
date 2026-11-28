"""Integrationstests: der ganze Weg von der Datenbank bis zur gespeicherten Bewertung.

Statt der echten MongoDB läuft eine Datenbank im Arbeitsspeicher (mongomock) mit einem kleinen, künstlichen
Datenbestand: sechs Softwareunternehmen, sechs Banken, der S&P 500, Zins, Risikoprämie und Bonitätstabelle.
Geprüft wird, was die Rechentests allein nicht zeigen: Stichtagsregel in den Abfragen, Pfadwahl, Bottom-up-Beta
aus der Vergleichsgruppe, Speicherung in drei Phasen, der systematische Rückblick und die Bewertungsübersicht.
"""

import math
from datetime import datetime, timedelta, timezone

import mongomock
import pytest

from app.db.schema import COMPANIES, COMPUTED_INPUTS, DCF_RESULTS, INDEX_CHANGES, MARKET_DATA, PRICES, RAW_DATA, STATEMENTS
from app.domain.valuation import MODEL_VERSION
from app.pipeline import backtest, screener
from app.pipeline.check import yearly_figures
from app.pipeline.inputs import collect_inputs
from app.pipeline.run import run_valuation

UTC = timezone.utc
SOFTWARE = [f"S{i}" for i in range(6)]
BANKS = [f"B{i}" for i in range(6)]
FIRST_QUARTER = datetime(2008, 3, 31, tzinfo=UTC)
FILING_LAG = timedelta(days=35)


def quarter_ends(last: datetime) -> list[datetime]:
    """Quartalsenden (31.03., 30.06., 30.09., 31.12.) bis einschließlich `last`."""
    ends, (year, month) = [], (FIRST_QUARTER.year, 3)
    while datetime(year, month, 1, tzinfo=UTC) <= last:
        day = 31 if month in (3, 12) else 30
        ends.append(datetime(year, month, day, tzinfo=UTC))
        year, month = (year + 1, 3) if month == 12 else (year, month + 3)
    return ends


def statements(ticker: str, number: int, last: datetime) -> list[dict]:
    """GuV, Cashflow und Bilanz je Quartal; Umsatz wächst 1 % je Quartal, Größe je Unternehmen verschieden."""
    docs, size = [], 1 + number / 10
    for k, end in enumerate(quarter_ends(last)):
        revenue = 20e9 * size * 1.01 ** k
        base = {"ticker": ticker, "period_end": end, "filing_date": end + FILING_LAG,
                "fiscal_year": end.year, "period": f"Q{(end.month - 1) // 3 + 1}"}
        docs += [
            {**base, "statement_type": "income_statement", "data": {
                "revenue": revenue, "operatingIncome": 0.3 * revenue, "incomeBeforeTax": 0.3 * revenue,
                "incomeTaxExpense": 0.045 * revenue, "interestExpense": 0.01 * revenue,
                "depreciationAndAmortization": 0.02 * revenue, "researchAndDevelopmentExpenses": 0.05 * revenue,
                "netIncome": 0.25 * revenue, "weightedAverageShsOutDil": 1e9 * size}},
            {**base, "statement_type": "cash_flow_statement", "data": {
                "capitalExpenditure": -0.04 * revenue, "changeInWorkingCapital": -0.005 * revenue,
                "dividendsPaid": -0.05 * revenue, "commonStockRepurchased": -0.05 * revenue,
                "commonStockIssued": 0.0}},
            {**base, "statement_type": "balance_sheet", "data": {
                "totalStockholdersEquity": 8 * revenue, "totalDebt": 2 * revenue,
                "cashAndCashEquivalents": 1 * revenue, "shortTermInvestments": 0.0, "longTermInvestments": 0.0}},
        ]
    return docs


def weekly_prices(ticker: str, beta: float, start: float, until: datetime) -> list[dict]:
    """Wöchentliche Schlusskurse: Marktbewegung × Beta plus eine eigene, vom Markt unabhängige Bewegung."""
    docs, day, market, own, i = [], datetime(2008, 1, 4, tzinfo=UTC), 1.0, 1.0, 0
    while day <= until:
        market *= 1 + 0.002 + 0.03 * math.sin(i * 0.9)
        own *= 1 + 0.01 * math.cos(i * 2.3 + start)
        docs.append({"ticker": ticker, "date": day, "close": start * market ** beta * own})
        day, i = day + timedelta(days=7), i + 1
    return docs


@pytest.fixture(scope="module")
def db():
    database = mongomock.MongoClient(tz_aware=True)["test"]
    last_quarter, last_price = datetime(2025, 12, 31, tzinfo=UTC), datetime(2026, 3, 1, tzinfo=UTC)
    for group, sector, industry in ((SOFTWARE, "Technology", "Software - Application"),
                                    (BANKS, "Financial Services", "Banks - Diversified")):
        for n, ticker in enumerate(group):
            database[COMPANIES].insert_one({"ticker": ticker, "name": ticker, "sector": sector,
                                            "industry": industry, "data": {"beta": 1.0}})
            database[STATEMENTS].insert_many(statements(ticker, n, last_quarter))
            database[PRICES].insert_many(weekly_prices(ticker, 0.8 + 0.1 * n, 50 + 10 * n, last_price))
            database[INDEX_CHANGES].insert_one({"date": datetime(2000, 1, 3, tzinfo=UTC), "added": ticker,
                                                "removed": None})
    database[PRICES].insert_many(weekly_prices("^GSPC", 1.0, 1000, last_price))
    for year in range(2005, 2026):
        database[MARKET_DATA].insert_one({"series": "risk_free_rate", "date": datetime(year, 1, 2, tzinfo=UTC),
                                          "value": 0.04})
        database[MARKET_DATA].insert_one({"series": "equity_risk_premium", "year": year, "value": 0.05})
        database[MARKET_DATA].insert_one({"series": "icr_table", "year": year, "classes": [
            {"min_icr": 8.5, "rating": "AAA", "spread": 0.006}, {"min_icr": 3.0, "rating": "A", "spread": 0.012},
            {"min_icr": -1e9, "rating": "D", "spread": 0.15}]})
    return database


def test_valuation_runs_end_to_end_and_saves_three_phases(db):
    day = datetime(2024, 11, 15, tzinfo=UTC)
    collected, v, run_id = run_valuation(db, "S0", day)
    assert v.path == "FCFF" and v.intrinsic_value > 0
    for collection in (RAW_DATA, COMPUTED_INPUTS, DCF_RESULTS):
        assert db[collection].count_documents({"run_id": run_id}) == 1
    assert db[DCF_RESULTS].find_one({"run_id": run_id})["model_version"] == MODEL_VERSION


def test_quarters_filed_after_the_valuation_date_are_not_used(db):
    """Das Quartal bis 30.09.2024 wird am 04.11.2024 eingereicht: am 16.10.2024 noch unbekannt."""
    before = collect_inputs(db, "S0", datetime(2024, 10, 16, tzinfo=UTC))
    after = collect_inputs(db, "S0", datetime(2024, 11, 15, tzinfo=UTC))
    assert "30.06.2024" in before.sources["known"]
    assert "30.09.2024" in after.sources["known"]


def test_bottom_up_beta_comes_from_the_industry(db):
    collected = collect_inputs(db, "S3", datetime(2024, 11, 15, tzinfo=UTC))
    detail = collected.beta_detail
    assert detail["group"] == "Branche „Software - Application“" and detail["peers"] == 6
    assert not detail["financial"]
    assert collected.inputs.beta != pytest.approx(detail["own"])       # nicht das eigene Beta


def test_banks_use_fcfe_and_an_unadjusted_peer_beta(db):
    collected = collect_inputs(db, "B0", datetime(2024, 11, 15, tzinfo=UTC))
    assert collected.path == "FCFE"
    assert collected.beta_detail["financial"]
    assert collected.inputs.beta == pytest.approx(collected.beta_detail["peer_median"])


def test_a_manual_beta_takes_precedence(db):
    collected = collect_inputs(db, "S0", datetime(2024, 11, 15, tzinfo=UTC), beta=1.0)
    assert collected.inputs.beta == 1.0 and collected.beta_detail == {}
    assert collected.sources["beta"] == "manuell vorgegeben"


def test_systematic_backtest_values_all_members_and_measures_excess_returns(db):
    day = datetime(2023, 11, 15, tzinfo=UTC)
    valued, members, errors = backtest.run_year(db, day)
    assert members == 12 and valued + len(errors) == 12
    assert backtest.run_year(db, day)[0] == 0                          # zweiter Lauf: nichts mehr zu tun
    points, dropped = backtest.collect_points(db, [day])
    assert len(points) == valued and dropped == {}
    end = day + timedelta(days=365)
    market = backtest.price_return(db, "^GSPC", day, end)
    p = next(p for p in points if p["ticker"] == "S2")
    assert p["excess"] == pytest.approx(backtest.price_return(db, "S2", day, end) - market)


def test_screener_values_all_members_once_and_groups_them(db):
    day = datetime(2022, 11, 15, tzinfo=UTC)
    calls = []
    members, errors = screener.screen(db, day, lambda n, count: calls.append((n, count)))
    assert len(members) == 12 and calls[-1] == (12, 12)
    rows = screener.load_results(db, day)
    assert len(rows) + len(errors) == 12
    assert {r["group"] for r in rows} <= {screener.UNDER, screener.SLIGHTLY_UNDER, screener.SLIGHTLY_OVER,
                                          screener.OVER}
    assert [r["difference_percent"] for r in rows] == sorted((r["difference_percent"] for r in rows), reverse=True)
    assert screener.screen(db, day)[1] == errors                        # zweiter Lauf: nur die Abbrüche erneut
    assert db[DCF_RESULTS].count_documents({"series": screener.SERIES, "valuation_date": day}) == len(rows)


def test_group_limits_match_the_model_signal():
    assert screener.group_of(0.20) == screener.UNDER
    assert screener.group_of(0.0) == screener.SLIGHTLY_UNDER
    assert screener.group_of(-0.01) == screener.SLIGHTLY_OVER
    assert screener.group_of(-0.21) == screener.OVER


def test_yearly_figures_carry_the_fcff_building_blocks(db):
    """Die Bausteine für die Ausreißer-Kästen ergeben zusammen den FCFF des Jahres."""
    years = yearly_figures(db, "S0", datetime(2024, 11, 15, tzinfo=UTC), False)
    y = years[-2]                                                        # letztes volles Geschäftsjahr
    assert y["ebit"] - y["taxes"] - y["capex"] + y["depreciation"] - y["delta_wc"] == pytest.approx(y["cash"])
    assert y["roc"] == pytest.approx(y["roc_earnings"] / y["roc_capital"])


def test_negative_capital_uses_the_industry_sales_to_capital(db):
    """Modell 2.4: Kapital in der Bilanz <= 0 (z. B. nach Aktienrückkäufen) -> Kapitalrendite aus eigener Marge ×
    Umsatz ÷ Kapital der Branche; die anderen fünf Softwarefirmen sind die Vergleichsgruppe."""
    query = {"ticker": "S5", "statement_type": "balance_sheet"}
    originals = {d["_id"]: d["data"]["totalStockholdersEquity"] for d in db[STATEMENTS].find(query)}
    try:
        for _id, equity in originals.items():
            db[STATEMENTS].update_one({"_id": _id}, {"$set": {"data.totalStockholdersEquity": -10 * equity}})
        collected = collect_inputs(db, "S5", datetime(2024, 11, 15, tzinfo=UTC))
        assert collected.sources["sales_to_capital"].endswith("Branche „Software - Application“ (n = 5)")
        _, v, _ = run_valuation(db, "S5", datetime(2024, 11, 15, tzinfo=UTC), save=False)
        assert v.computed["sales_to_capital"] == pytest.approx(collected.inputs.sales_to_capital)
        assert any("Umsatz ÷ Kapital der Branche" in n for n in v.notes)
    finally:
        for _id, equity in originals.items():
            db[STATEMENTS].update_one({"_id": _id}, {"$set": {"data.totalStockholdersEquity": equity}})