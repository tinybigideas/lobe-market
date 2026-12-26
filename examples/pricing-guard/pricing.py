"""Mutable target module: fixed-price engineering quote calibrator."""

from __future__ import annotations

FLOOR_HOURLY_RATE = 140.0


def quote_job(job: dict) -> float:
    """Return a deterministic fixed-price quote in GBP for a scoped engineering job."""
    base_hours = float(job["base_hours"])
    # Baseline naive model: flat markup with no complexity, urgency, or clarity adjustment.
    raw = base_hours * 165.0
    floor = base_hours * FLOOR_HOURLY_RATE
    return round(max(floor, raw), 2)
