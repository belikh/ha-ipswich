"""Tests for spatial proximity and geometry centroid helpers."""

from __future__ import annotations

import pytest

from custom_components.ipswich.proximity import (
    feature_centroid,
    has_valid_coordinates,
    haversine_km,
)


def test_haversine_zero_distance() -> None:
    assert haversine_km(-27.614, 152.760, -27.614, 152.760) == pytest.approx(0.0)


def test_haversine_ipswich_to_amberley() -> None:
    dist = haversine_km(-27.614, 152.760, -27.638, 152.711)
    assert 5.0 < dist < 6.0


@pytest.mark.parametrize(
    ("lat", "lon", "expected"),
    [
        (-27.614, 152.760, True),
        (90.0, 180.0, True),
        (-90.0, -180.0, True),
        (90.1, 152.0, False),
        (-27.0, 181.0, False),
        (None, 152.0, False),
        (-27.0, None, False),
        (float("nan"), 152.0, False),
        (-27.0, float("inf"), False),
    ],
)
def test_has_valid_coordinates(lat, lon, expected) -> None:
    assert has_valid_coordinates(lat, lon) is expected


def test_feature_centroid_geojson_point() -> None:
    result = feature_centroid({"type": "Point", "coordinates": [152.76, -27.61]})
    assert result == (-27.61, 152.76)


def test_feature_centroid_geojson_geometry_collection_prefers_point() -> None:
    geom = {
        "type": "GeometryCollection",
        "geometries": [
            {
                "type": "LineString",
                "coordinates": [[152.70, -27.60], [152.72, -27.62]],
            },
            {"type": "Point", "coordinates": [152.77, -27.61]},
        ],
    }
    assert feature_centroid(geom) == (-27.61, 152.77)


def test_feature_centroid_geojson_geometry_collection_without_point() -> None:
    geom = {
        "type": "GeometryCollection",
        "geometries": [
            {"type": "LineString", "coordinates": [[152.70, -27.60], [152.74, -27.64]]}
        ],
    }
    lat, lon = feature_centroid(geom) or (0.0, 0.0)
    assert lat == pytest.approx(-27.62)
    assert lon == pytest.approx(152.72)


def test_feature_centroid_geojson_polygon() -> None:
    geom = {
        "type": "Polygon",
        "coordinates": [
            [[152.0, -27.0], [153.0, -27.0], [153.0, -28.0], [152.0, -28.0]]
        ],
    }
    lat, lon = feature_centroid(geom) or (0.0, 0.0)
    assert lat == pytest.approx(-27.5)
    assert lon == pytest.approx(152.5)


def test_feature_centroid_arcgis_point_and_rings() -> None:
    assert feature_centroid({"x": 152.75, "y": -27.62}) == (-27.62, 152.75)
    rings = {"rings": [[[152.0, -27.0], [152.2, -27.2]]]}
    lat, lon = feature_centroid(rings) or (0.0, 0.0)
    assert lat == pytest.approx(-27.1)
    assert lon == pytest.approx(152.1)


@pytest.mark.parametrize(
    "bad_geom",
    [
        None,
        {},
        {"type": "Point", "coordinates": [True, False]},
        {"type": "Point", "coordinates": [200.0, -27.0]},
        {"type": "GeometryCollection", "geometries": "bad"},
        {"x": True, "y": -27.0},
    ],
)
def test_feature_centroid_rejects_invalid(bad_geom) -> None:
    assert feature_centroid(bad_geom) is None
