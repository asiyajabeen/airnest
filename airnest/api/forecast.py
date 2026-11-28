"""Open-Meteo air-quality fetch with an offline fallback.

Open-Meteo is free and needs no API key. Data is modelled, not street-level.
"""
from __future__ import annotations

import json
from typing import Dict, List, Tuple
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from ..core.models import ValidationError

CITIES: Dict[str, Tuple[float, float]] = {
    "Delhi": (28.6139, 77.2090),
    "Noida": (28.5355, 77.3910),
    "Gurugram": (28.4595, 77.0266),
    "Ghaziabad": (28.6692, 77.4538),
    "Faridabad": (28.4089, 77.3178),
}

# Typical Delhi winter diurnal shape (ug/m3): worst at night/early morning,
# cleanest mid-afternoon. Used ONLY when the live API is unreachable.
SAMPLE_DELHI_WINTER: List[float] = [
    230, 240, 250, 255, 255, 250, 235, 215, 190, 165, 140, 120,
    105, 95, 90, 95, 110, 140, 175, 205, 225, 235, 235, 232,
]

API_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"


def search_locations(query: str, timeout: float = 6.0) -> List[dict]:
    """Find worldwide cities or postal codes for use with the forecast API."""
    query = query.strip()
    if len(query) < 2:
        raise ValidationError("Enter at least two characters for a location search")
    params = urlencode({"name": query, "count": 8, "language": "en", "format": "json"})
    try:
        with urlopen(f"{GEOCODING_URL}?{params}", timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (URLError, TimeoutError, ValueError, OSError) as exc:
        raise RuntimeError("Could not search locations. Check your internet connection and try again.") from exc
    results = payload.get("results", [])
    if not results:
        return []
    return [{
        "name": row.get("name", query),
        "admin1": row.get("admin1", ""),
        "country": row.get("country", ""),
        "latitude": float(row["latitude"]),
        "longitude": float(row["longitude"]),
        "timezone": row.get("timezone", "auto"),
    } for row in results if "latitude" in row and "longitude" in row]


def build_url(lat: float, lon: float, timezone: str = "Asia/Kolkata") -> str:
    if not -90 <= lat <= 90 or not -180 <= lon <= 180:
        raise ValidationError("Latitude/longitude out of range")
    q = urlencode({
        "latitude": lat, "longitude": lon, "hourly": "pm2_5",
        "forecast_days": 1, "timezone": timezone or "auto",
    })
    return f"{API_URL}?{q}"


def parse_pm25(payload: dict) -> List[float]:
    """Extract 24 hourly PM2.5 values; fill missing readings by neighbours."""
    try:
        vals = payload["hourly"]["pm2_5"][:24]
    except (KeyError, TypeError) as exc:
        raise ValidationError("Unexpected API response shape") from exc
    if len(vals) < 24:
        raise ValidationError("API returned fewer than 24 hourly values")
    clean: List[float] = []
    last = next((v for v in vals if v is not None), None)
    if last is None:
        raise ValidationError("API returned no PM2.5 values")
    for v in vals:
        last = v if v is not None else last
        clean.append(float(last))
    return clean


def get_outdoor_pm25(city: str, timeout: float = 6.0) -> Tuple[List[float], str]:
    """Return (24 hourly values, source label). Falls back to sample data."""
    if city not in CITIES:
        raise ValidationError(f"Unsupported city: {city}")
    lat, lon = CITIES[city]
    try:
        with urlopen(build_url(lat, lon), timeout=timeout) as resp:  # nosec B310
            data = json.loads(resp.read().decode("utf-8"))
        return parse_pm25(data), "Open-Meteo live forecast"
    except (URLError, TimeoutError, ValueError, OSError, ValidationError):
        return list(SAMPLE_DELHI_WINTER), "Offline sample (typical Delhi winter day)"


def get_outdoor_pm25_for_location(location: dict, timeout: float = 6.0) -> Tuple[List[float], str]:
    """Fetch the local forecast for a geocoded location; never substitute another city."""
    try:
        url = build_url(location["latitude"], location["longitude"],
                        location.get("timezone", "auto"))
        with urlopen(url, timeout=timeout) as resp:  # nosec B310
            data = json.loads(resp.read().decode("utf-8"))
        return parse_pm25(data), "Open-Meteo local forecast"
    except (URLError, TimeoutError, ValueError, OSError, ValidationError, KeyError) as exc:
        raise RuntimeError(
            "The local air forecast is unavailable right now. Please try again shortly."
        ) from exc
