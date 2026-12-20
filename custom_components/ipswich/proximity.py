"""Spatial proximity and geometry helpers (WGS84)."""

from __future__ import annotations

import math
from typing import Any

EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return great-circle distance in kilometres between two WGS84 points."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    )
    clamped = min(1.0, max(0.0, a))
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(clamped))


def has_valid_coordinates(latitude: float | None, longitude: float | None) -> bool:
    """Return True when *latitude* and *longitude* are finite WGS84 coordinates."""
    if latitude is None or longitude is None:
        return False
    return (
        math.isfinite(latitude)
        and math.isfinite(longitude)
        and -90.0 <= latitude <= 90.0
        and -180.0 <= longitude <= 180.0
    )


def _mean_lon_lat(coords: list[tuple[float, float]]) -> tuple[float, float] | None:
    """Return (latitude, longitude) centroid from a list of (lon, lat) pairs."""
    if not coords:
        return None
    lon_sum = sum(pt[0] for pt in coords)
    lat_sum = sum(pt[1] for pt in coords)
    count = len(coords)
    lat = lat_sum / count
    lon = lon_sum / count
    if not has_valid_coordinates(lat, lon):
        return None
    return (lat, lon)


def _extract_pairs(raw: Any) -> list[tuple[float, float]]:
    """Recursively extract (lon, lat) coordinate pairs from nested lists."""
    if not isinstance(raw, list) or not raw:
        return []
    first = raw[0]
    if (
        isinstance(first, (int, float))
        and not isinstance(first, bool)
        and len(raw) >= 2
    ):
        second = raw[1]
        if isinstance(second, (int, float)) and not isinstance(second, bool):
            return [(float(first), float(second))]
        return []
    pairs: list[tuple[float, float]] = []
    for item in raw:
        pairs.extend(_extract_pairs(item))
    return pairs


def feature_centroid(geometry: dict[str, Any] | None) -> tuple[float, float] | None:
    """Return ``(latitude, longitude)`` centroid for GeoJSON or ArcGIS geometry.

    Supports GeoJSON ``Point``, ``MultiPoint``, ``LineString``,
    ``MultiLineString``, ``Polygon``, ``MultiPolygon``, and
    ``GeometryCollection`` (preferring any embedded ``Point`` when present), as
    well as ArcGIS ``x``/``y``, ``points``, ``paths``, and ``rings``.
    """
    if not isinstance(geometry, dict) or not geometry:
        return None

    # ArcGIS Point
    if "x" in geometry and "y" in geometry:
        x = geometry.get("x")
        y = geometry.get("y")
        if (
            isinstance(x, (int, float))
            and not isinstance(x, bool)
            and isinstance(y, (int, float))
            and not isinstance(y, bool)
        ):
            lat, lon = float(y), float(x)
            return (lat, lon) if has_valid_coordinates(lat, lon) else None
        return None

    # ArcGIS MultiPoint / Polyline / Polygon
    for key in ("points", "paths", "rings"):
        if key in geometry:
            return _mean_lon_lat(_extract_pairs(geometry.get(key)))

    geo_type = geometry.get("type")
    if geo_type == "GeometryCollection":
        geometries = geometry.get("geometries")
        if not isinstance(geometries, list):
            return None
        # TMR road incidents include both LineString segments and a Point pin.
        for sub in geometries:
            if isinstance(sub, dict) and sub.get("type") == "Point":
                point = feature_centroid(sub)
                if point is not None:
                    return point
        all_points: list[tuple[float, float]] = []
        for sub in geometries:
            if isinstance(sub, dict):
                sub_centroid = feature_centroid(sub)
                if sub_centroid is not None:
                    all_points.append((sub_centroid[1], sub_centroid[0]))
        return _mean_lon_lat(all_points)

    coords = geometry.get("coordinates")
    if isinstance(geo_type, str) and coords is not None:
        if geo_type == "Point":
            if (
                isinstance(coords, list)
                and len(coords) >= 2
                and isinstance(coords[0], (int, float))
                and not isinstance(coords[0], bool)
                and isinstance(coords[1], (int, float))
                and not isinstance(coords[1], bool)
            ):
                lat, lon = float(coords[1]), float(coords[0])
                return (lat, lon) if has_valid_coordinates(lat, lon) else None
            return None
        if geo_type in (
            "MultiPoint",
            "LineString",
            "MultiLineString",
            "Polygon",
            "MultiPolygon",
        ):
            return _mean_lon_lat(_extract_pairs(coords))

    return None
