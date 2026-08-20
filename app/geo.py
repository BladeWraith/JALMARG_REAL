from __future__ import annotations

import math
from typing import Iterable, Sequence


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def point_on_segment(
    lat1: float, lon1: float, lat2: float, lon2: float, t: float
) -> tuple[float, float]:
    return lat1 + (lat2 - lat1) * t, lon1 + (lon2 - lon1) * t


def min_dist_to_polyline_m(
    lat: float, lon: float, a: Sequence[float], b: Sequence[float], samples: int = 6
) -> float:
    best = float("inf")
    for i in range(samples + 1):
        t = i / samples
        plat, plon = point_on_segment(a[0], a[1], b[0], b[1], t)
        best = min(best, haversine_m(lat, lon, plat, plon))
    return best


def nearest(lat: float, lon: float, points: Iterable[tuple[str, float, float]]) -> tuple[str, float]:
    best_id = ""
    best_d = float("inf")
    for pid, plat, plon in points:
        d = haversine_m(lat, lon, plat, plon)
        if d < best_d:
            best_id, best_d = pid, d
    return best_id, best_d
