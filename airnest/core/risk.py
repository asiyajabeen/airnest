"""Per-person exposure, risk bands and impact metrics."""
from __future__ import annotations

from typing import Dict, Sequence

from .constants import (
    CPCB_PM25_24H,
    N95_REDUCTION,
    SENSITIVITY,
    WHO_PM25_24H,
)
from .models import Member, ValidationError


def category(pm25: float) -> str:
    """Plain-language band for a PM2.5 value (ug/m3)."""
    if pm25 < 0:
        raise ValidationError("PM2.5 cannot be negative")
    if pm25 <= WHO_PM25_24H:
        return "Good"
    if pm25 <= 30:
        return "Fair"
    if pm25 <= CPCB_PM25_24H:
        return "Poor"
    if pm25 <= 120:
        return "Very poor"
    return "Severe"


def mean(values: Sequence[float]) -> float:
    if not values:
        raise ValidationError("Empty series")
    return sum(values) / len(values)


def person_exposure(member: Member, indoor: Sequence[float],
                    outdoor: Sequence[float], outdoor_hours: Sequence[int] = (),
                    wears_n95_outside: bool = False) -> float:
    """24h mean exposure (ug/m3) for one person.

    They are indoors except during `outdoor_hours`, when they breathe outdoor air.
    """
    if len(indoor) != 24 or len(outdoor) != 24:
        raise ValidationError("Series must have 24 values")
    out_set = set(outdoor_hours)
    total = 0.0
    for h in range(24):
        if h in out_set:
            c = outdoor[h] * (1 - N95_REDUCTION if wears_n95_outside else 1.0)
        else:
            c = indoor[h]
        total += c
    return total / 24


def risk_score(member: Member, exposure: float) -> float:
    """Exposure weighted by sensitivity, relative to the WHO guideline (1.0 = at guideline)."""
    return round(exposure * SENSITIVITY[member.kind] / WHO_PM25_24H, 2)


def percent_reduction(before: float, after: float) -> float:
    if before <= 0:
        return 0.0
    return round(max(0.0, (before - after) / before * 100), 1)


def impact_summary(members: Sequence[Member], baseline: Dict[str, Sequence[float]],
                   outdoor: Sequence[float], plan_outdoor_hours: Sequence[int],
                   naive_outdoor_hours: Sequence[int],
                   n95_for_outdoor: bool = False) -> Dict[str, Dict[str, float]]:
    """Per-member before/after exposure and % reduction."""
    result: Dict[str, Dict[str, float]] = {}
    for m in members:
        before = person_exposure(m, baseline["baseline"], outdoor, naive_outdoor_hours)
        after = person_exposure(m, baseline["plan"], outdoor, plan_outdoor_hours,
                                wears_n95_outside=n95_for_outdoor)
        result[m.name] = {
            "before": round(before, 1),
            "after": round(after, 1),
            "reduction_pct": percent_reduction(before, after),
            "risk_after": risk_score(m, after),
            "band_after": category(after),
        }
    return result
