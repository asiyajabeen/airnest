"""Find the cleanest hours for ventilating and for outdoor activity."""
from __future__ import annotations

from typing import List, Sequence, Set, Tuple

from .models import ValidationError


def cleanest_window(outdoor: Sequence[float], length: int = 2,
                    allowed: range = range(8, 21)) -> Tuple[int, float]:
    """Return (start_hour, mean_pm25) of the lowest-average run of `length` hours.

    Only windows fully inside `allowed` (default 8:00-21:00) are considered,
    so we never recommend airing the house at 3 AM.
    """
    if len(outdoor) != 24:
        raise ValidationError("Outdoor series must have 24 hourly values")
    if length < 1:
        raise ValidationError("Window length must be at least 1")
    best = None
    for start in allowed:
        end = start + length
        if end > allowed.stop:
            break
        mean = sum(outdoor[start:end]) / length
        if best is None or mean < best[1]:
            best = (start, mean)
    if best is None:
        raise ValidationError("No valid window")
    return best


def ventilation_hours(outdoor: Sequence[float], max_hours: int = 3,
                      ceiling: float = 150.0) -> Set[int]:
    """Hours (daytime) when opening windows is worthwhile.

    Picks up to `max_hours` of the lowest outdoor readings between 8:00 and 20:00,
    but only if they are under `ceiling` ug/m3 (otherwise keep windows shut).
    """
    candidates = sorted(range(8, 21), key=lambda h: outdoor[h])
    return {h for h in candidates[:max_hours] if outdoor[h] <= ceiling}


def worst_hours(outdoor: Sequence[float], n: int = 4) -> List[int]:
    """The n hours with the highest outdoor PM2.5, sorted by hour."""
    return sorted(sorted(range(24), key=lambda h: -outdoor[h])[:n])
