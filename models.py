"""Typed data structures and input validation for AirNest."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

HOME_PRESETS = {
    # preset: (default floor area m2, ceiling height m)
    "1 room / 1RK": (14.0, 2.8),
    "1BHK": (30.0, 2.8),
    "2BHK": (50.0, 2.8),
    "Custom layout": (30.0, 2.8),
}

MEMBER_TYPES = ("adult", "child", "elder", "pregnant", "asthma_copd")
COOKING_FUELS = ("lpg", "induction", "wood_chulha", "none")
VENTILATION = ("windows_sealed", "one_window", "cross_ventilation")
DEVICES = ("none", "diy_filter_box", "purifier")


class ValidationError(ValueError):
    """Raised when user input is out of range or malformed."""


@dataclass(frozen=True)
class Member:
    name: str
    kind: str  # one of MEMBER_TYPES
    sleeps_near_window: bool = False

    def __post_init__(self) -> None:
        if self.kind not in MEMBER_TYPES:
            raise ValidationError(f"Unknown member type: {self.kind}")
        if not self.name.strip():
            raise ValidationError("Member name cannot be empty")


@dataclass(frozen=True)
class Home:
    preset: str
    area_m2: float
    ceiling_m: float
    ventilation: str
    cooking_fuel: str
    device: str
    members: List[Member] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.preset not in HOME_PRESETS:
            raise ValidationError(f"Unknown home preset: {self.preset}")
        if not 6 <= self.area_m2 <= 500:
            raise ValidationError("Total floor area must be between 6 and 500 m2")
        if not 2.0 <= self.ceiling_m <= 5.0:
            raise ValidationError("Ceiling height must be between 2 and 5 m")
        if self.ventilation not in VENTILATION:
            raise ValidationError(f"Unknown ventilation: {self.ventilation}")
        if self.cooking_fuel not in COOKING_FUELS:
            raise ValidationError(f"Unknown cooking fuel: {self.cooking_fuel}")
        if self.device not in DEVICES:
            raise ValidationError(f"Unknown device: {self.device}")
        if not 1 <= len(self.members) <= 12:
            raise ValidationError("Add between 1 and 12 family members")

    @property
    def volume_m3(self) -> float:
        return self.area_m2 * self.ceiling_m
