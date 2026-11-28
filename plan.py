"""Build the day plan: deterministic facts + budget-tiered actions per person."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Sequence

from .indoor_model import baseline_and_plan
from .models import Home
from .risk import category, impact_summary, mean
from .windows import cleanest_window, ventilation_hours, worst_hours


@dataclass(frozen=True)
class Action:
    tier: int  # 0, 500 or 5000 (rupees)
    title: str
    detail: str


def fmt_hour(h: int) -> str:
    suffix = "AM" if h < 12 else "PM"
    return f"{(h % 12) or 12}:00 {suffix}"


def build_actions(home: Home, outdoor: Sequence[float]) -> List[Action]:
    """Actions are chosen from facts about the home and the forecast."""
    start, avg = cleanest_window(outdoor, 2)
    vent = sorted(ventilation_hours(outdoor))
    worst = worst_hours(outdoor, 4)
    actions: List[Action] = []

    if vent:
        actions.append(Action(0, "Air the room in the cleanest hours",
            f"Open windows only around {fmt_hour(start)}-{fmt_hour(start + 2)} "
            f"(outdoor ~{avg:.0f} ug/m3). Keep them shut during "
            f"{', '.join(fmt_hour(h) for h in worst)}."))
    else:
        actions.append(Action(0, "Keep windows shut today",
            "Outdoor air is too polluted at every hour to air the room safely."))

    if home.cooking_fuel != "none":
        actions.append(Action(0, "Reduce cooking smoke",
            "Run a kitchen exhaust fan while cooking and for 15 minutes afterwards, if "
            "available. Keep windows shut during polluted hours; use the cleanest window "
            "time above if you need extra ventilation. Keep children away from the stove."))

    actions.append(Action(0, "Protect the sleeping corner",
        "Children and elders sleep farthest from the stove and door gap. "
        "Seal door and window gaps with cloth or tape."))

    if home.device == "none":
        actions.append(Action(500, "Build a DIY filter box (Corsi-Rosenthal)",
            "Strap a MERV-13 or better filter to a box fan. Place it near the "
            "sleeping corner and run it on low at night."))
        actions.append(Action(500, "N95 for the person who travels",
            "A well-fitted N95 cuts outdoor exposure far more than a cloth mask."))
        actions.append(Action(5000, "Buy a HEPA purifier sized for your room",
            f"For {home.area_m2:.0f} m2 choose a CADR of about "
            f"{home.volume_m3 * 5:.0f} m3/h or more."))
    if home.cooking_fuel in ("lpg", "wood_chulha"):
        actions.append(Action(5000, "Switch one meal to induction",
            "Induction removes most cooking particles in a small room."))
    return actions


def build_plan(home: Home, outdoor: Sequence[float]) -> Dict[str, object]:
    """Run the model and return every number the UI or LLM may quote."""
    vent = ventilation_hours(outdoor)
    sims = baseline_and_plan(home, outdoor, vent)
    start, _ = cleanest_window(outdoor, 2)
    plan_outside = [start]
    naive_outside = [8, 9, 10, 17, 18]
    impact = impact_summary(home.members, sims, outdoor, plan_outside, naive_outside,
                            n95_for_outdoor=True)
    return {
        "outdoor_mean": round(mean(outdoor), 1),
        "outdoor_band": category(mean(outdoor)),
        "cleanest_start": start,
        "vent_hours": sorted(vent),
        "worst_hours": worst_hours(outdoor, 4),
        "indoor_baseline": sims["baseline"],
        "indoor_plan": sims["plan"],
        "impact": impact,
        "actions": build_actions(home, outdoor),
    }
