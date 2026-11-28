"""Single-zone indoor PM2.5 mass-balance model.

dC/dt = (ACH*P*Cout + S/V) - (ACH + k + CADR/V) * C

Solved per hour with the exact solution for constant coefficients.
All numbers are computed here, never by the LLM.
"""
from __future__ import annotations

import math
from typing import Dict, List, Sequence, Set

from .constants import (
    ACH_CLOSED,
    ACH_OPEN,
    CADR,
    COOKING_MINUTES,
    DEPOSITION,
    EMISSION_UG_PER_MIN,
    PENETRATION,
)
from .models import Home, ValidationError


def step_concentration(
    c0: float, c_out: float, ach: float, volume_m3: float,
    cadr_m3h: float = 0.0, source_ug_per_h: float = 0.0,
) -> float:
    """Advance indoor PM2.5 (ug/m3) by one hour."""
    if volume_m3 <= 0:
        raise ValidationError("Volume must be positive")
    if c0 < 0 or c_out < 0:
        raise ValidationError("Concentrations cannot be negative")
    loss = ach + DEPOSITION + cadr_m3h / volume_m3
    gain = ach * PENETRATION * c_out + source_ug_per_h / volume_m3
    c_eq = gain / loss
    return c_eq + (c0 - c_eq) * math.exp(-loss)


def cooking_source(fuel: str) -> float:
    """PM2.5 emitted (ug) during one hour that contains a meal."""
    return EMISSION_UG_PER_MIN[fuel] * COOKING_MINUTES


def simulate_day(
    home: Home,
    outdoor: Sequence[float],
    open_hours: Set[int] = frozenset(),
    cook_hours: Sequence[int] = (7, 19),
    exhaust_on_cook: bool = False,
) -> List[float]:
    """Hourly indoor PM2.5 for a 24-hour outdoor series (index = hour of day)."""
    if len(outdoor) != 24:
        raise ValidationError("Outdoor series must have 24 hourly values")
    conc = outdoor[0] * PENETRATION
    out: List[float] = []
    for h in range(24):
        windows_open = h in open_hours
        ach = (ACH_OPEN if windows_open else ACH_CLOSED)[home.ventilation]
        if exhaust_on_cook and h in cook_hours:
            ach += 2.0
        source = cooking_source(home.cooking_fuel) if h in cook_hours else 0.0
        conc = step_concentration(
            conc, outdoor[h], ach, home.volume_m3, CADR[home.device], source
        )
        out.append(round(conc, 1))
    return out


def baseline_and_plan(
    home: Home, outdoor: Sequence[float],
    plan_open_hours: Set[int],
) -> Dict[str, List[float]]:
    """Compare a naive day (windows open 8-20, no exhaust) with the planned day."""
    naive_open = set(range(8, 20)) if home.ventilation != "windows_sealed" else set()
    return {
        "baseline": simulate_day(home, outdoor, naive_open),
        "plan": simulate_day(home, outdoor, plan_open_hours, exhaust_on_cook=True),
    }
