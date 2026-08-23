"""NCR weather cells for localized rainfall.

Simulation mode (the 0–120 mm slider) still owns a single test value when
zones are off. Live mode never copies that slider into a cell, and a missing
observation is never stored as 0 mm.
"""

from __future__ import annotations

from datetime import datetime, timezone

import httpx

from app.geo import haversine_m
from app.rainfall import OPEN_METEO

# Conservative stand-in when live rain is missing/stale. Not dry, not the slider.
UNCERTAIN_MM = 40.0

ZONES = [
    {"id": "central", "name": "Central Delhi", "lat": 28.632, "lon": 77.220},
    {"id": "south", "name": "South Delhi", "lat": 28.535, "lon": 77.215},
    {"id": "east", "name": "East Delhi", "lat": 28.638, "lon": 77.305},
    {"id": "west", "name": "West Delhi", "lat": 28.651, "lon": 77.102},
    {"id": "north", "name": "North Delhi", "lat": 28.715, "lon": 77.185},
    {"id": "gurugram", "name": "Gurugram", "lat": 28.459, "lon": 77.027},
    {"id": "noida", "name": "Noida", "lat": 28.574, "lon": 77.325},
    {"id": "ghaziabad", "name": "Ghaziabad", "lat": 28.670, "lon": 77.420},
    {"id": "faridabad", "name": "Faridabad", "lat": 28.408, "lon": 77.318},
]

_CACHE: dict = {"pack": None}


def reset_cache() -> None:
    _CACHE["pack"] = None


def nearest_zone_id(lat: float, lon: float) -> str:
    best_id = ZONES[0]["id"]
    best_d = 1e18
    for z in ZONES:
        dlat = lat - z["lat"]
        dlon = lon - z["lon"]
        d = dlat * dlat + dlon * dlon
        if d < best_d:
            best_id, best_d = z["id"], d
    return best_id


def nearest_zone(lat: float, lon: float, zones: list[dict] | None = None) -> dict:
    cells = zones if zones else ZONES
    return min(cells, key=lambda z: haversine_m(lat, lon, z["lat"], z["lon"]))


def fingerprint(zones: list[dict] | None) -> str:
    if not zones:
        return ""
    return "|".join(f"{z['id']}:{z.get('status')}:{z.get('rain_mm')}" for z in zones)


def _parse_block(data: dict) -> tuple[float, float, float]:
    current = float((data.get("current") or {}).get("precipitation") or 0)
    hourly = data.get("hourly") or {}
    precip = [float(x or 0) for x in (hourly.get("precipitation") or [])]
    past3 = sum(precip[:3]) if precip else current
    suggested = max(past3 * 3, current * 6, 0.0)
    return current, past3, min(suggested, 120.0)


def _download_blocks() -> list[dict]:
    lats = ",".join(str(z["lat"]) for z in ZONES)
    lons = ",".join(str(z["lon"]) for z in ZONES)
    params = {
        "latitude": lats,
        "longitude": lons,
        "current": "precipitation,rain",
        "hourly": "precipitation",
        "past_hours": 3,
        "forecast_days": 1,
        "timezone": "Asia/Kolkata",
    }
    with httpx.Client(timeout=12.0) as client:
        r = client.get(OPEN_METEO, params=params)
        r.raise_for_status()
        payload = r.json()
    return payload if isinstance(payload, list) else [payload]


def fetch_zones() -> dict:
    try:
        blocks = _download_blocks()
        zones = []
        for i, zone in enumerate(ZONES):
            current = past3 = suggested = None
            status = "unavailable"
            ok = False
            if i < len(blocks):
                try:
                    current, past3, suggested = _parse_block(blocks[i])
                    status = "ok"
                    ok = True
                except Exception:
                    current = past3 = suggested = None
                    status = "unavailable"
                    ok = False
            zones.append(
                {
                    **zone,
                    "ok": ok,
                    "status": status,
                    "current_mm": None if current is None else round(current, 2),
                    "past3h_mm": None if past3 is None else round(past3, 2),
                    "rain_mm": None if suggested is None else round(suggested, 1),
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
            )
        pack = {
            "ok": True,
            "stale": False,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "source": "Open-Meteo",
            "zones": zones,
        }
        _CACHE["pack"] = pack
        return pack
    except Exception:
        cached = _CACHE.get("pack")
        if cached and cached.get("zones"):
            zones = [
                {**z, "ok": False, "status": "stale"}
                for z in cached["zones"]
            ]
            return {
                "ok": False,
                "stale": True,
                "fetched_at": cached.get("fetched_at"),
                "source": "Open-Meteo (stale cache)",
                "zones": zones,
            }
        return {
            "ok": False,
            "stale": False,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "source": "Open-Meteo (unavailable)",
            "zones": [
                {
                    **z,
                    "ok": False,
                    "status": "unavailable",
                    "current_mm": None,
                    "past3h_mm": None,
                    "rain_mm": None,
                    "updated_at": None,
                }
                for z in ZONES
            ],
        }


def rain_at(lat: float, lon: float, zones: list[dict] | None, default_mm: float) -> tuple[float, str | None]:
    """Slider helper. Live callers should use rain_reading() so missing ≠ 0."""
    if not zones:
        return default_mm, None
    nearest = nearest_zone(lat, lon, zones)
    mm = nearest.get("rain_mm")
    if mm is None:
        return UNCERTAIN_MM, nearest.get("name")
    return float(mm), nearest.get("name")


def rain_reading(lat: float, lon: float, zones: list[dict] | None, default_mm: float) -> dict:
    if not zones:
        return {
            "rain_mm": default_mm,
            "zone_id": None,
            "zone_name": None,
            "status": "slider",
            "uncertain": False,
        }
    nearest = nearest_zone(lat, lon, zones)
    status = nearest.get("status") or ("ok" if nearest.get("ok") else "unavailable")
    mm = nearest.get("rain_mm")
    if mm is None or status == "unavailable":
        return {
            "rain_mm": UNCERTAIN_MM,
            "zone_id": nearest.get("id"),
            "zone_name": nearest.get("name"),
            "status": "unavailable",
            "uncertain": True,
        }
    return {
        "rain_mm": float(mm),
        "zone_id": nearest.get("id"),
        "zone_name": nearest.get("name"),
        "status": status,
        "uncertain": status == "stale",
    }


reset_cache = reset_cache
reset_cache = reset_cache
_download_blocks = _download_blocks
_download_blocks = _download_blocks
