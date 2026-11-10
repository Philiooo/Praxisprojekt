"""Bewertung ausführen und speichern – dreiphasiger Ablauf nach WI-Projekt Kap. 6.2.

Phase 1  Rohdaten zum Stichtag mit Quellenangabe      -> raw_data
Phase 2  berechnete Kennzahlen und Unternehmenstyp     -> computed_inputs
Phase 3  Projektion, Terminal Value, fairer Wert       -> dcf_results

Alle drei Dokumente eines Laufs tragen dieselbe run_id. Es wird nur angefügt, nie überschrieben
(append-only): Jede Bewertung bleibt mit ihren damaligen Eingaben nachvollziehbar.
"""

import uuid
from dataclasses import asdict
from datetime import datetime, timezone

from pymongo import DESCENDING
from pymongo.database import Database

from app.db.schema import COMPUTED_INPUTS, DCF_RESULTS, RAW_DATA
from app.domain.valuation import MODEL_VERSION, Valuation
from app.pipeline.inputs import CollectedInputs, collect_inputs, evaluate


def save_valuation(db: Database, day: datetime, collected: CollectedInputs, v: Valuation,
                   now: datetime, series: str | None = None) -> str:
    """Schreibt die drei Phasen eines Laufs. Rückgabe: run_id.
    series: Kennzeichen für automatisch erzeugte Reihen (z. B. "verlauf"), None bei Einzelbewertungen."""
    run_id = uuid.uuid4().hex                         # zufällige, eindeutige Kennung des Laufs
    common = {"run_id": run_id, "ticker": v.ticker, "valuation_date": day, "created_at": now, "series": series}

    db[RAW_DATA].insert_one({
        **common,
        "path": collected.path,
        "inputs": asdict(collected.inputs),
        "rating_table": [asdict(r) for r in collected.rating_table] if collected.rating_table else None,
        "sources": collected.sources,
    })
    db[COMPUTED_INPUTS].insert_one({
        **common,
        "model_version": MODEL_VERSION,
        "company_type": v.company_type,
        "values": v.computed,
    })
    db[DCF_RESULTS].insert_one({
        **common,
        "model_version": MODEL_VERSION,
        "path": v.path,
        "company_type": v.company_type,
        "intrinsic_value": v.intrinsic_value,
        "market_price": v.market_price,
        "difference_percent": v.difference_percent,
        "undervalued": v.intrinsic_value > v.market_price,
        "investment_signal": v.investment_signal,
        "projection": [asdict(p) for p in v.projection],
        "terminal": v.terminal,
        "bridge": v.bridge,
        "notes": v.notes,
    })
    return run_id


def run_valuation(db: Database, ticker: str, day: datetime, beta: float | None = None,
                  debt_ratio_stable: float | None = None, save: bool = True,
                  now: datetime | None = None, series: str | None = None) -> tuple[CollectedInputs, Valuation, str | None]:
    """Phase 1 bis 3 in einem Aufruf. Rückgabe: (Eingaben, Bewertung, run_id oder None)."""
    collected = collect_inputs(db, ticker, day, beta, debt_ratio_stable)
    valuation = evaluate(collected)
    run_id = (save_valuation(db, day, collected, valuation, now or datetime.now(timezone.utc), series)
              if save else None)
    return collected, valuation, run_id


def latest_results(db: Database, ticker: str, limit: int = 10) -> list[dict]:
    """Die letzten Bewertungen eines Unternehmens, neueste zuerst (ohne Projektion)."""
    fields = {"_id": 0, "projection": 0, "terminal": 0, "bridge": 0}
    return list(db[DCF_RESULTS].find({"ticker": ticker}, fields).sort("created_at", DESCENDING).limit(limit))