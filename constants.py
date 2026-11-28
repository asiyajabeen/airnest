"""Scientific constants and thresholds.

Sources (verify before final submission; cited in README):
- WHO Global Air Quality Guidelines 2021: PM2.5 24h = 15 ug/m3
- India CPCB NAAQS: PM2.5 24h = 60 ug/m3
- Air-change rates: typical residential ranges from building-science literature
- Corsi-Rosenthal box: CADR roughly 300-600 m3/h per box (varies with fan/filters)
These are estimates for planning, NOT medical measurements.
"""

WHO_PM25_24H = 15.0
CPCB_PM25_24H = 60.0

# Air changes per hour (exchange with outdoors) by ventilation setup.
# "closed" = windows shut but normal leakage; "open" = window opened by the family.
ACH_CLOSED = {"windows_sealed": 0.3, "one_window": 0.5, "cross_ventilation": 0.7}
ACH_OPEN = {"windows_sealed": 1.5, "one_window": 3.0, "cross_ventilation": 8.0}

# Fraction of outdoor PM2.5 that penetrates indoors when air leaks in.
PENETRATION = 0.7
# Natural deposition loss (per hour).
DEPOSITION = 0.2

# Clean air delivery rate in m3/h by device.
CADR = {"none": 0.0, "diy_filter_box": 250.0, "purifier": 200.0}

# Indoor emission sources in micrograms of PM2.5 per minute while active.
# Rough literature-based planning values; README flags them as estimates.
EMISSION_UG_PER_MIN = {
    "lpg": 1500.0,
    "induction": 300.0,
    "wood_chulha": 9000.0,
    "none": 0.0,
}
COOKING_MINUTES = 40  # per meal

# Risk multiplier per member type: scales exposure into a risk score.
SENSITIVITY = {
    "adult": 1.0,
    "child": 1.5,
    "elder": 1.6,
    "pregnant": 1.6,
    "asthma_copd": 2.0,
}

# Sleep hours (local clock) assumed for everyone.
SLEEP_HOURS = tuple(list(range(22, 24)) + list(range(0, 6)))

# N95 effective reduction for a well-fitted mask (planning value).
N95_REDUCTION = 0.8
