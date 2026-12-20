"""Pure, zero-I/O parsers for Ipswich City Council and Queensland public feeds."""

from __future__ import annotations

import html as html_lib
import json
import re
import xml.etree.ElementTree as ET
from datetime import UTC, date, datetime, timedelta
from html.parser import HTMLParser
from typing import Any

from .const import (
    FIRE_DANGER_DISTRICT_V1,
    FIRE_DANGER_DISTRICT_V2,
    IPSWICH_LGA_FILTER,
    QLD_COUNTY_CODE,
    SEQWATER_TARGET_DAMS,
)
from .models import (
    AirQualityReading,
    BushfireWarning,
    CapitalProject,
    CouncilOutage,
    DamLevel,
    DisasterBulletin,
    DisasterOperation,
    EvacuationCentre,
    FireDangerRating,
    HolidayEvent,
    LibrarySite,
    PowerOutage,
    RoadIncident,
    SchoolClosure,
    WeatherObservation,
    WeatherWarning,
)
from .proximity import feature_centroid, has_valid_coordinates, haversine_km


def _clean_str(value: Any) -> str | None:
    """Return a stripped non-empty string, or None."""
    if value is None:
        return None
    text = " ".join(str(value).split())
    return text if text else None


def _clean_float(value: Any) -> float | None:
    """Parse a finite float from raw API data, returning None on sentinels/errors."""
    if value is None or isinstance(value, bool):
        return None
    text = str(value).strip().replace(",", "")
    if not text or text in ("-", "N/A", "null", "None"):
        return None
    try:
        num = float(text)
    except ValueError:
        return None
    return num if num == num and num not in (float("inf"), float("-inf")) else None


def _clean_int(value: Any, *, default: int | None = None) -> int | None:
    """Parse an integer from raw API data, returning *default* on error."""
    num = _clean_float(value)
    if num is None:
        return default
    return round(num)


def _check_safe_xml(xml_text: str) -> None:
    """Reject DTD or entity declarations before calling stdlib ElementTree."""
    upper = xml_text.upper()
    if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
        raise ValueError("Refusing to parse XML containing DTD or entity declarations")


def decode_possibly_double_json(raw: Any) -> Any:
    """Decode JSON values that upstream QIT Plus endpoints double-encode as strings."""
    current = raw
    for _ in range(2):
        if isinstance(current, str):
            text = current.strip()
            if not text:
                return None
            try:
                current = json.loads(text)
            except json.JSONDecodeError:
                return None
        else:
            break
    return current


def _parse_bom_utc(raw: Any) -> datetime | None:
    """Parse a BoM ``aifstime_utc`` timestamp (``YYYYMMDDHHMMSS``) as UTC datetime."""
    text = _clean_str(raw)
    if not text or len(text) < 14 or not text[:14].isdigit():
        return None
    try:
        return datetime.strptime(text[:14], "%Y%m%d%H%M%S").replace(tzinfo=UTC)
    except ValueError:
        return None


def parse_ims_road_incidents(
    raw_payload: Any,
    lat: float,
    lon: float,
    radius_km: float,
) -> list[RoadIncident]:
    """Parse double-encoded GeoJSON from Ipswich Traffic ``imsRoad``."""
    payload = decode_possibly_double_json(raw_payload)
    if not isinstance(payload, dict):
        return []
    features = payload.get("features")
    if not isinstance(features, list):
        return []

    incidents: list[RoadIncident] = []
    for idx, feat in enumerate(features):
        if not isinstance(feat, dict):
            continue
        centroid = feature_centroid(feat.get("geometry"))
        if centroid is None:
            continue
        feat_lat, feat_lon = centroid
        distance = haversine_km(lat, lon, feat_lat, feat_lon)
        if distance > radius_km:
            continue
        props = feat.get("properties") or {}
        if not isinstance(props, dict):
            props = {}
        inc_id = _clean_str(props.get("id") or props.get("incident_id")) or str(idx)
        road = _clean_str(props.get("road") or props.get("roadName"))
        suburb = _clean_str(props.get("suburb") or props.get("locality"))
        title = (
            _clean_str(props.get("title") or props.get("description") or road)
            or "Council Road Closure"
        )
        incidents.append(
            RoadIncident(
                incident_id=inc_id,
                source="ims_road",
                title=title,
                road=road,
                suburb=suburb,
                status=_clean_str(props.get("status")),
                reason=_clean_str(props.get("reason") or props.get("event_type")),
                event_type=_clean_str(props.get("event_type") or props.get("type")),
                impact_type=_clean_str(props.get("impact") or props.get("impact_type")),
                delay=_clean_str(props.get("delay")),
                description=_clean_str(props.get("description")),
                advice=_clean_str(props.get("advice")),
                latitude=feat_lat,
                longitude=feat_lon,
                distance_km=round(distance, 2),
                last_updated=_clean_str(
                    props.get("last_updated") or payload.get("published")
                ),
            )
        )
    incidents.sort(key=lambda item: item.distance_km)
    return incidents


def parse_tmr_road_incidents(
    raw_payload: Any,
    lat: float,
    lon: float,
    radius_km: float,
) -> list[RoadIncident]:
    """Parse double-encoded array from Ipswich Traffic ``tmrRoadData``."""
    payload = decode_possibly_double_json(raw_payload)
    items = payload.get("features") if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        return []

    incidents: list[RoadIncident] = []
    for idx, feat in enumerate(items):
        if not isinstance(feat, dict):
            continue
        centroid = feature_centroid(feat.get("geometry"))
        if centroid is None:
            continue
        feat_lat, feat_lon = centroid
        distance = haversine_km(lat, lon, feat_lat, feat_lon)
        if distance > radius_km:
            continue
        props = feat.get("properties") or {}
        if not isinstance(props, dict):
            props = {}
        road_summary = props.get("road_summary")
        if not isinstance(road_summary, dict):
            road_summary = {}
        impact = props.get("impact")
        if not isinstance(impact, dict):
            impact = {}

        inc_id = _clean_str(props.get("id")) or str(idx)
        road = _clean_str(road_summary.get("road_name"))
        suburb = _clean_str(road_summary.get("locality"))
        description = _clean_str(props.get("description"))
        title = description or road or "TMR Road Incident"
        incidents.append(
            RoadIncident(
                incident_id=inc_id,
                source="tmr_road",
                title=title,
                road=road,
                suburb=suburb,
                status=_clean_str(props.get("status")),
                reason=_clean_str(
                    props.get("event_subtype") or props.get("event_due_to")
                ),
                event_type=_clean_str(props.get("event_type")),
                impact_type=_clean_str(impact.get("impact_type")),
                delay=_clean_str(impact.get("delay")),
                description=description,
                advice=_clean_str(props.get("advice")),
                latitude=feat_lat,
                longitude=feat_lon,
                distance_km=round(distance, 2),
                last_updated=_clean_str(
                    props.get("last_updated") or props.get("published")
                ),
            )
        )
    incidents.sort(key=lambda item: item.distance_km)
    return incidents


def parse_disaster_roads(
    payload: Any,
    lat: float,
    lon: float,
    radius_km: float,
) -> list[RoadIncident]:
    """Parse ``roads.json`` from the Ipswich Disaster Dashboard."""
    if not isinstance(payload, dict):
        return []
    data = payload.get("data")
    if not isinstance(data, dict):
        return []
    closures = data.get("roadClosures")
    if not isinstance(closures, list):
        return []

    incidents: list[RoadIncident] = []
    for idx, item in enumerate(closures):
        if not isinstance(item, dict):
            continue
        geom = item.get("geometry")
        centroid = feature_centroid(geom) if isinstance(geom, dict) else None
        if centroid is None:
            raw_lat = _clean_float(item.get("latitude") or item.get("lat"))
            raw_lon = _clean_float(
                item.get("longitude") or item.get("lng") or item.get("lon")
            )
            if not has_valid_coordinates(raw_lat, raw_lon):
                continue
            assert raw_lat is not None and raw_lon is not None
            centroid = (raw_lat, raw_lon)
        feat_lat, feat_lon = centroid
        distance = haversine_km(lat, lon, feat_lat, feat_lon)
        if distance > radius_km:
            continue
        props = item.get("properties")
        src = props if isinstance(props, dict) else item
        inc_id = _clean_str(src.get("id") or src.get("roadClosureId")) or str(idx)
        road = _clean_str(src.get("road") or src.get("roadName") or src.get("street"))
        suburb = _clean_str(src.get("suburb") or src.get("locality"))
        title = (
            _clean_str(src.get("title") or src.get("name") or road) or "Road Closure"
        )
        incidents.append(
            RoadIncident(
                incident_id=inc_id,
                source="disaster_roads",
                title=title,
                road=road,
                suburb=suburb,
                status=_clean_str(src.get("status")),
                reason=_clean_str(src.get("reason") or src.get("eventType")),
                event_type=_clean_str(src.get("eventType") or src.get("type")),
                impact_type=_clean_str(src.get("impact") or src.get("impactType")),
                delay=_clean_str(src.get("delay")),
                description=_clean_str(src.get("description") or src.get("details")),
                advice=_clean_str(src.get("advice")),
                latitude=feat_lat,
                longitude=feat_lon,
                distance_km=round(distance, 2),
                last_updated=_clean_str(src.get("lastUpdated") or payload.get("date")),
            )
        )
    incidents.sort(key=lambda item: item.distance_km)
    return incidents


def parse_bushfire_warnings(
    payload: Any,
    lat: float,
    lon: float,
    radius_km: float,
) -> list[BushfireWarning]:
    """Parse QFD S3 ``bushfireAlert.json`` GeoJSON within *radius_km*."""
    if not isinstance(payload, dict):
        return []
    features = payload.get("features")
    if not isinstance(features, list):
        return []

    warnings: list[BushfireWarning] = []
    for idx, feat in enumerate(features):
        if not isinstance(feat, dict):
            continue
        centroid = feature_centroid(feat.get("geometry"))
        if centroid is None:
            continue
        feat_lat, feat_lon = centroid
        distance = haversine_km(lat, lon, feat_lat, feat_lon)
        if distance > radius_km:
            continue
        props = feat.get("properties") or {}
        if not isinstance(props, dict):
            props = {}
        uid = (
            _clean_str(props.get("UniqueID") or props.get("OBJECTID")) or f"warn_{idx}"
        )
        title = _clean_str(props.get("WarningTitle")) or "Bushfire Warning"
        level = _clean_str(props.get("WarningLevel")) or "Advice"
        warnings.append(
            BushfireWarning(
                unique_id=uid,
                title=title,
                level=level,
                call_to_action=_clean_str(props.get("CallToAction")),
                text=_clean_str(props.get("WarningText")),
                latitude=feat_lat,
                longitude=feat_lon,
                distance_km=round(distance, 2),
            )
        )
    warnings.sort(key=lambda item: item.distance_km)
    return warnings


def parse_evacuation_centres(
    payload: Any,
    lat: float,
    lon: float,
) -> list[EvacuationCentre]:
    """Parse ``evacuation_centres.json`` from the Ipswich Disaster Dashboard."""
    if not isinstance(payload, dict):
        return []
    data = payload.get("data")
    if not isinstance(data, dict):
        return []

    status_map: dict[str, str] = {}
    for entry in data.get("centersStatus") or []:
        if not isinstance(entry, dict):
            continue
        key = _clean_str(entry.get("id") or entry.get("centerId") or entry.get("name"))
        val = _clean_str(entry.get("status") or entry.get("state"))
        if key and val:
            status_map[key.lower()] = val

    centres: list[EvacuationCentre] = []
    for idx, item in enumerate(data.get("centers") or []):
        if not isinstance(item, dict):
            continue
        props = item.get("properties")
        src = props if isinstance(props, dict) else item
        cid = _clean_str(src.get("id") or src.get("centerId")) or str(idx)
        name = (
            _clean_str(src.get("name") or src.get("centerName") or src.get("title"))
            or "Evacuation Centre"
        )
        status = (
            _clean_str(src.get("status") or src.get("openStatus"))
            or status_map.get(cid.lower())
            or status_map.get(name.lower())
        )
        geom = item.get("geometry")
        centroid = feature_centroid(geom) if isinstance(geom, dict) else None
        if centroid is None:
            raw_lat = _clean_float(src.get("latitude") or src.get("lat"))
            raw_lon = _clean_float(
                src.get("longitude") or src.get("lng") or src.get("lon")
            )
            if has_valid_coordinates(raw_lat, raw_lon):
                assert raw_lat is not None and raw_lon is not None
                centroid = (raw_lat, raw_lon)
        c_lat = centroid[0] if centroid is not None else None
        c_lon = centroid[1] if centroid is not None else None
        dist = (
            round(haversine_km(lat, lon, c_lat, c_lon), 2)
            if c_lat is not None and c_lon is not None
            else None
        )
        centres.append(
            EvacuationCentre(
                centre_id=cid,
                name=name,
                suburb=_clean_str(src.get("suburb") or src.get("locality")),
                address=_clean_str(src.get("address")),
                status=status,
                capacity=_clean_str(src.get("capacity")),
                details=_clean_str(src.get("details") or src.get("description")),
                latitude=c_lat,
                longitude=c_lon,
                distance_km=dist,
            )
        )
    centres.sort(
        key=lambda item: (item.distance_km is None, item.distance_km or 0.0, item.name)
    )
    return centres


def parse_council_outages(
    payload: Any,
    lat: float,
    lon: float,
    radius_km: float,
) -> list[CouncilOutage]:
    """Parse GeoJSON ``outages.json`` from the Ipswich Disaster Dashboard."""
    if not isinstance(payload, dict):
        return []
    data = payload.get("data")
    if not isinstance(data, dict):
        return []
    features = data.get("features")
    if not isinstance(features, list):
        return []

    outages: list[CouncilOutage] = []
    for idx, feat in enumerate(features):
        if not isinstance(feat, dict):
            continue
        props = feat.get("properties") or {}
        if not isinstance(props, dict):
            props = {}
        centroid = feature_centroid(feat.get("geometry"))
        c_lat: float | None = None
        c_lon: float | None = None
        dist: float | None = None
        if centroid is not None:
            c_lat, c_lon = centroid
            raw_dist = haversine_km(lat, lon, c_lat, c_lon)
            if raw_dist > radius_km:
                continue
            dist = round(raw_dist, 2)
        oid = _clean_str(props.get("id") or props.get("outageId")) or str(idx)
        outages.append(
            CouncilOutage(
                outage_id=oid,
                title=_clean_str(props.get("title") or props.get("name")) or "Outage",
                outage_type=_clean_str(props.get("type") or props.get("category")),
                status=_clean_str(props.get("status")),
                description=_clean_str(
                    props.get("description") or props.get("details")
                ),
                latitude=c_lat,
                longitude=c_lon,
                distance_km=dist,
            )
        )
    outages.sort(
        key=lambda item: (item.distance_km is None, item.distance_km or 0.0, item.title)
    )
    return outages


def parse_energex_outages(
    payload: Any,
    *,
    lga_filter: str = IPSWICH_LGA_FILTER,
) -> list[PowerOutage]:
    """Parse Energex unplanned power outages filtered to Ipswich City."""
    if not isinstance(payload, dict):
        return []
    rows = payload.get("data")
    if not isinstance(rows, list):
        return []

    target = lga_filter.strip().lower()
    outages: list[PowerOutage] = []
    for idx, item in enumerate(rows):
        if not isinstance(item, dict):
            continue
        council = (_clean_str(item.get("council")) or "").lower()
        if target and council != target:
            continue
        event_id = _clean_str(item.get("event")) or f"outage_{idx}"
        customers = _clean_int(item.get("customersAffected"), default=0) or 0
        raw_streets = item.get("streets")
        streets = (
            tuple(s for raw in raw_streets if (s := _clean_str(raw)) is not None)
            if isinstance(raw_streets, list)
            else ()
        )
        outages.append(
            PowerOutage(
                event_id=event_id,
                suburb=_clean_str(item.get("suburb")),
                cause=_clean_str(item.get("cause")),
                status=_clean_str(item.get("status")),
                customers_affected=max(0, customers),
                restore_time=_clean_str(item.get("restoreTime")),
                streets=streets,
            )
        )
    outages.sort(key=lambda item: (-item.customers_affected, item.event_id))
    return outages


def parse_disaster_bulletins(payload: Any) -> list[DisasterBulletin]:
    """Parse ``bulletins.json`` from the Ipswich Disaster Dashboard."""
    if not isinstance(payload, dict):
        return []
    rows = payload.get("data")
    if not isinstance(rows, list):
        return []

    bulletins: list[DisasterBulletin] = []
    for idx, item in enumerate(rows):
        if not isinstance(item, dict):
            continue
        bid = _clean_str(item.get("id") or item.get("bulletinId")) or str(idx)
        title = (
            _clean_str(item.get("title") or item.get("heading") or item.get("subject"))
            or "Emergency Bulletin"
        )
        bulletins.append(
            DisasterBulletin(
                bulletin_id=bid,
                title=title,
                message=_clean_str(
                    item.get("message") or item.get("body") or item.get("description")
                ),
                published=_clean_str(
                    item.get("published") or item.get("date") or item.get("created")
                ),
            )
        )
    return bulletins


def parse_disaster_operations(payload: Any) -> list[DisasterOperation]:
    """Parse ``operations.json`` (LDCC activation status) from the dashboard."""
    if not isinstance(payload, dict):
        return []
    rows = payload.get("data")
    if not isinstance(rows, list):
        return []

    ops: list[DisasterOperation] = []
    for idx, item in enumerate(rows):
        if not isinstance(item, dict):
            continue
        oid = _clean_str(item.get("id") or item.get("operationId")) or str(idx)
        name = _clean_str(item.get("name") or item.get("title")) or "LDCC Operation"
        ops.append(
            DisasterOperation(
                operation_id=oid,
                name=name,
                status=_clean_str(item.get("status")),
                level=_clean_str(item.get("level") or item.get("activationLevel")),
                details=_clean_str(item.get("details") or item.get("description")),
            )
        )
    return ops


def parse_school_closures(
    payload: Any,
    *,
    lga_filter: str = IPSWICH_LGA_FILTER,
) -> list[SchoolClosure]:
    """Parse ``qld_school_closures.json`` filtered to Ipswich City."""
    if not isinstance(payload, dict):
        return []
    batches = payload.get("data")
    if not isinstance(batches, list):
        return []

    target = lga_filter.strip().lower()
    closures: list[SchoolClosure] = []
    for batch in batches:
        if not isinstance(batch, dict):
            continue
        valid_at = _clean_str(batch.get("validAt"))
        items = batch.get("closures")
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            lga = _clean_str(
                item.get("lga")
                or item.get("localGovernmentArea")
                or item.get("council")
            )
            if target and lga and lga.lower() != target:
                continue
            name = (
                _clean_str(
                    item.get("schoolName") or item.get("school") or item.get("name")
                )
                or "Closed School"
            )
            closures.append(
                SchoolClosure(
                    school_name=name,
                    suburb=_clean_str(item.get("suburb") or item.get("locality")),
                    lga=lga,
                    status=_clean_str(item.get("status")),
                    reason=_clean_str(item.get("reason") or item.get("details")),
                    valid_at=valid_at,
                )
            )
    return closures


def parse_fire_danger_rating(
    v2_payload: Any,
    v1_payload: Any = None,
    *,
    district_v2: str = FIRE_DANGER_DISTRICT_V2,
    district_v1: str = FIRE_DANGER_DISTRICT_V1,
) -> FireDangerRating | None:
    """Parse Southeast Coast fire danger rating with v1 fallback for TOBAN."""
    rating: str | None = None
    toban: str | None = None
    district_name = "Southeast Coast"
    forecast_date: str | None = None
    published: str | None = None

    if isinstance(v2_payload, dict):
        published = _clean_str(v2_payload.get("published"))
        data_v2 = v2_payload.get("data")
        if isinstance(data_v2, dict):
            entry_v2 = data_v2.get(district_v2)
            if isinstance(entry_v2, dict):
                district_name = (
                    _clean_str(entry_v2.get("districtName")) or district_name
                )
                forecasts = entry_v2.get("forecasts")
                if isinstance(forecasts, list) and forecasts:
                    first = forecasts[0]
                    if isinstance(first, dict):
                        forecast_date = _clean_str(first.get("date"))
                        rating = _clean_str(first.get("rating"))
                        raw_toban = _clean_str(first.get("toban"))
                        if raw_toban and raw_toban.lower() != "unknown":
                            toban = raw_toban

    if isinstance(v1_payload, dict):
        if published is None:
            published = _clean_str(v1_payload.get("published"))
        data_v1 = v1_payload.get("data")
        if isinstance(data_v1, dict):
            entry_v1 = data_v1.get(district_v1)
            if isinstance(entry_v1, dict):
                if not district_name:
                    district_name = (
                        _clean_str(entry_v1.get("districtName")) or "Southeast Coast"
                    )
                if rating is None:
                    rating = _clean_str(entry_v1.get("rating"))
                if toban is None:
                    raw_v1_toban = _clean_str(entry_v1.get("toban"))
                    if raw_v1_toban and raw_v1_toban.lower() != "unknown":
                        toban = raw_v1_toban

    if rating is None:
        return None
    return FireDangerRating(
        district_code=district_v2,
        district_name=district_name,
        rating=rating,
        toban=toban,
        forecast_date=forecast_date,
        published=published,
    )


def parse_bom_warnings_rss(xml_text: str) -> list[WeatherWarning]:
    """Parse BoM Queensland weather warnings RSS (``IDZ00056``)."""
    if not xml_text or not xml_text.strip():
        return []
    _check_safe_xml(xml_text)
    root = ET.fromstring(xml_text)
    warnings: list[WeatherWarning] = []
    for item in root.findall("./channel/item"):
        title = _clean_str(item.findtext("title"))
        if not title:
            continue
        warnings.append(
            WeatherWarning(
                title=title,
                link=_clean_str(item.findtext("link")),
                published=_clean_str(item.findtext("pubDate")),
                guid=_clean_str(item.findtext("guid")),
            )
        )
    return warnings


def parse_bom_observation(payload: Any) -> WeatherObservation | None:
    """Parse BoM ``IDQ60801.94568.json`` surface observations for Amberley."""
    if not isinstance(payload, dict):
        return None
    obs = payload.get("observations")
    if not isinstance(obs, dict):
        return None
    rows = obs.get("data")
    if not isinstance(rows, list) or not rows:
        return None
    latest = rows[0]
    if not isinstance(latest, dict):
        return None
    header = obs.get("header")
    header_name = (
        _clean_str(header[0].get("name"))
        if isinstance(header, list) and header and isinstance(header[0], dict)
        else None
    )
    return WeatherObservation(
        station_name=_clean_str(latest.get("name")) or header_name or "Amberley",
        latitude=_clean_float(latest.get("lat")),
        longitude=_clean_float(latest.get("lon")),
        observed_at=_parse_bom_utc(latest.get("aifstime_utc")),
        air_temp=_clean_float(latest.get("air_temp")),
        apparent_temp=_clean_float(latest.get("apparent_t")),
        rel_humidity=_clean_int(latest.get("rel_hum")),
        wind_dir=_clean_str(latest.get("wind_dir")),
        wind_speed_kmh=_clean_int(latest.get("wind_spd_kmh")),
        wind_gust_kmh=_clean_int(latest.get("gust_kmh")),
        pressure_hpa=_clean_float(latest.get("press")),
        rain_trace_mm=_clean_float(latest.get("rain_trace")),
    )


def parse_air_quality_xml(
    xml_text: str,
    lat: float,
    lon: float,
) -> AirQualityReading | None:
    """Parse QLD DESI SEQ air quality XML and return the nearest station."""
    if not xml_text or not xml_text.strip():
        return None
    _check_safe_xml(xml_text)
    root = ET.fromstring(xml_text)
    best: AirQualityReading | None = None

    for station in root.findall(".//station"):
        st_lat = _clean_float(station.attrib.get("latitude"))
        st_lon = _clean_float(station.attrib.get("longitude"))
        if not has_valid_coordinates(st_lat, st_lon):
            continue
        assert st_lat is not None and st_lon is not None
        dist = haversine_km(lat, lon, st_lat, st_lon)
        if best is not None and dist >= best.distance_km:
            continue

        pm25: float | None = None
        pm25_rating: str | None = None
        pm10: float | None = None
        pm10_rating: str | None = None
        ozone: float | None = None
        no2: float | None = None
        so2: float | None = None
        visibility: float | None = None
        overall_index: float | None = None
        overall_rating: str | None = None

        for meas in station.findall("measurement"):
            m_name = (meas.attrib.get("name") or "").strip().lower()
            m_val = _clean_float(meas.text)
            m_rating = _clean_str(meas.attrib.get("rating_name"))
            m_idx = _clean_float(meas.attrib.get("index"))
            if m_idx is not None and (overall_index is None or m_idx > overall_index):
                overall_index = m_idx
                overall_rating = m_rating
            if "pm2.5" in m_name:
                pm25 = m_val
                pm25_rating = m_rating
            elif "pm10" in m_name:
                pm10 = m_val
                pm10_rating = m_rating
            elif "ozone" in m_name:
                ozone = m_val
            elif "nitrogen dioxide" in m_name:
                no2 = m_val
            elif "sulfur dioxide" in m_name or "sulphur dioxide" in m_name:
                so2 = m_val
            elif "visibility" in m_name:
                visibility = m_val

        m_date = _clean_str(station.attrib.get("measurementdate"))
        m_hour = _clean_str(station.attrib.get("measurementhour"))
        measured_at: str | None = None
        if m_date and m_hour:
            measured_at = f"{m_date}T{int(m_hour):02d}:00:00+10:00"
        elif m_date:
            measured_at = m_date

        best = AirQualityReading(
            station_name=_clean_str(station.attrib.get("name")) or "Unknown Station",
            station_url=_clean_str(station.attrib.get("information")),
            latitude=st_lat,
            longitude=st_lon,
            distance_km=round(dist, 2),
            measured_at=measured_at,
            overall_rating=overall_rating,
            overall_index=overall_index,
            pm25=pm25,
            pm25_rating=pm25_rating,
            pm10=pm10,
            pm10_rating=pm10_rating,
            ozone=ozone,
            no2=no2,
            so2=so2,
            visibility_km=visibility,
        )
    return best


class _SeqwaterTableParser(HTMLParser):
    """Parse Seqwater dam-levels table rows (percentage, volume, capacity, time)."""

    def __init__(self) -> None:
        super().__init__()
        self._in_tr = False
        self._in_td = False
        self._in_dam_link = False
        self._td_class = ""
        self._td_buf: list[str] = []
        self._name_buf: list[str] = []
        self._name: str | None = None
        self._source_id: str | None = None
        self._capacity_ml: float | None = None
        self._volume_ml: float | None = None
        self._pct: float | None = None
        self._updated: str | None = None
        self.rows: list[DamLevel] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        cls = attr_map.get("class") or ""
        href = attr_map.get("href") or ""
        if tag == "tr":
            self._in_tr = True
            self._name = None
            self._source_id = None
            self._capacity_ml = None
            self._volume_ml = None
            self._pct = None
            self._updated = None
        elif self._in_tr and tag == "td":
            self._in_td = True
            self._td_class = cls
            self._td_buf = []
        elif self._in_tr and tag == "a":
            if href.startswith("/dams/") and self._name is None:
                self._in_dam_link = True
                self._name_buf = []
            elif "dam-levels#source=" in href:
                match = re.search(r"source=(\d+)", href)
                if match:
                    self._source_id = match.group(1)

    def handle_data(self, data: str) -> None:
        if self._in_dam_link:
            self._name_buf.append(data)
        if self._in_td:
            self._td_buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._in_dam_link:
            text = _clean_str("".join(self._name_buf))
            if text:
                self._name = text
            self._in_dam_link = False
            self._name_buf = []
        elif tag == "td" and self._in_td:
            text = _clean_str(html_lib.unescape("".join(self._td_buf))) or ""
            classes = self._td_class.split()
            if "percent" in classes:
                match = re.search(r"(\d+(?:\.\d+)?)\s*%", text)
                if match:
                    self._pct = float(match.group(1))
            elif "volume" in classes and "supply" in classes:
                compact = re.sub(r"[,\s]+", "", text.replace("ML", ""))
                self._capacity_ml = _clean_float(compact)
            elif "volume" in classes:
                compact = re.sub(r"[,\s]+", "", text.replace("ML", ""))
                self._volume_ml = _clean_float(compact)
            elif "observation" in classes and text:
                self._updated = text
            self._in_td = False
            self._td_class = ""
            self._td_buf = []
        elif tag == "tr" and self._in_tr:
            if self._name is not None and self._pct is not None:
                self.rows.append(
                    DamLevel(
                        key="",
                        name=self._name,
                        percentage=self._pct,
                        volume_ml=self._volume_ml,
                        capacity_ml=self._capacity_ml,
                        last_updated=self._updated,
                        source_id=self._source_id,
                    )
                )
            self._in_tr = False


class _SeqwaterListParser(HTMLParser):
    """Fallback parser for Seqwater ``dam-levels-list__name`` cards."""

    def __init__(self) -> None:
        super().__init__()
        self._in_name = False
        self._in_pct = False
        self._buf: list[str] = []
        self._name: str | None = None
        self._pct: float | None = None
        self._source_id: str | None = None
        self.rows: list[DamLevel] = []

    def _flush(self) -> None:
        if self._name is not None and self._pct is not None:
            self.rows.append(
                DamLevel(
                    key="",
                    name=self._name,
                    percentage=self._pct,
                    source_id=self._source_id,
                )
            )
        self._name = None
        self._pct = None
        self._source_id = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        cls = attr_map.get("class") or ""
        href = attr_map.get("href") or ""
        if tag == "li":
            self._flush()
        if "dam-levels#source=" in href:
            match = re.search(r"source=(\d+)", href)
            if match:
                self._source_id = match.group(1)
        if "dam-levels-list__name" in cls:
            self._in_name = True
            self._buf = []
        elif "dam-levels-list__current-percentage" in cls:
            self._in_pct = True
            self._buf = []

    def handle_data(self, data: str) -> None:
        if self._in_name or self._in_pct:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "li":
            self._flush()
        elif self._in_name and tag == "div":
            self._name = _clean_str("".join(self._buf))
            self._in_name = False
            self._buf = []
        elif self._in_pct and tag == "div":
            text = "".join(self._buf).strip()
            match = re.search(r"(\d+(?:\.\d+)?)\s*%", text)
            if match:
                self._pct = float(match.group(1))
            self._in_pct = False
            self._buf = []

    def close(self) -> None:
        """Flush trailing dam row."""
        self._flush()
        super().close()


def parse_seqwater_dams_html(html_text: str) -> dict[str, DamLevel]:
    """Parse Seqwater dam-levels HTML (table view first, list fallback)."""
    table_parser = _SeqwaterTableParser()
    table_parser.feed(html_text)
    table_parser.close()

    candidates = table_parser.rows
    if not candidates:
        list_parser = _SeqwaterListParser()
        list_parser.feed(html_text)
        list_parser.close()
        candidates = list_parser.rows

    dams: dict[str, DamLevel] = {}
    for row in candidates:
        lowered = row.name.lower()
        for key, target in SEQWATER_TARGET_DAMS.items():
            if target.lower() in lowered and key not in dams:
                dams[key] = DamLevel(
                    key=key,
                    name=row.name,
                    percentage=row.percentage,
                    volume_ml=row.volume_ml,
                    capacity_ml=row.capacity_ml,
                    last_updated=row.last_updated,
                    source_id=row.source_id,
                )
    return dams


def parse_capital_projects(
    payload: Any,
    lat: float,
    lon: float,
    radius_km: float,
) -> list[CapitalProject]:
    """Parse ``Projects_Infrastructure.JSON`` within *radius_km*."""
    if not isinstance(payload, dict):
        return []
    features = payload.get("features")
    if not isinstance(features, list):
        return []

    projects: list[CapitalProject] = []
    for idx, feat in enumerate(features):
        if not isinstance(feat, dict):
            continue
        centroid = feature_centroid(feat.get("geometry"))
        if centroid is None:
            continue
        feat_lat, feat_lon = centroid
        dist = haversine_km(lat, lon, feat_lat, feat_lon)
        if dist > radius_km:
            continue
        props = feat.get("properties") or {}
        if not isinstance(props, dict):
            props = {}
        divisions = tuple(
            f"Division {num}"
            for num in (1, 2, 3, 4)
            if (_clean_str(props.get(f"DIVISION {num}")) or "").upper() == "T"
        )
        major_raw = (_clean_str(props.get("MAJOR_PROJECT")) or "").lower()
        projects.append(
            CapitalProject(
                project_id=_clean_str(props.get("ID")) or str(idx),
                title=_clean_str(props.get("PROJECT_NAME")) or "Capital Project",
                suburb=_clean_str(props.get("SUBURB")),
                reference=_clean_str(props.get("COUNCIL_REFERENCE")),
                phase=_clean_str(props.get("PHASE_OF_WORK")),
                status=_clean_str(props.get("PROJECT_STATUS")),
                description=_clean_str(props.get("PROJECT_DESCRIPTION")),
                major_project=major_raw in ("yes", "true", "y", "1"),
                managed_by=_clean_str(props.get("MANAGED_BY")),
                divisions=divisions,
                latitude=feat_lat,
                longitude=feat_lon,
                distance_km=round(dist, 2),
                date_updated=_clean_str(props.get("DATE_UPDATED")),
            )
        )
    projects.sort(key=lambda item: item.distance_km)
    return projects


def parse_libraries_geojson(
    payload: Any,
    lat: float,
    lon: float,
) -> tuple[LibrarySite | None, LibrarySite | None]:
    """Parse Ipswich library locations into ``(nearest_branch, nearest_mobile)``."""
    if not isinstance(payload, dict):
        return (None, None)
    features = payload.get("features")
    if not isinstance(features, list):
        return (None, None)

    nearest_branch: LibrarySite | None = None
    nearest_mobile: LibrarySite | None = None

    for feat in features:
        if not isinstance(feat, dict):
            continue
        centroid = feature_centroid(feat.get("geometry"))
        if centroid is None:
            continue
        feat_lat, feat_lon = centroid
        dist = haversine_km(lat, lon, feat_lat, feat_lon)
        props = feat.get("properties") or {}
        if not isinstance(props, dict):
            props = {}
        site_type = _clean_str(props.get("TYPE")) or "Branch"
        site = LibrarySite(
            name=_clean_str(props.get("LIBRARY")) or "Ipswich Library",
            site_type=site_type,
            location=_clean_str(props.get("LOCATION")),
            latitude=feat_lat,
            longitude=feat_lon,
            distance_km=round(dist, 2),
        )
        if site_type.lower() == "mobile":
            if nearest_mobile is None or dist < nearest_mobile.distance_km:
                nearest_mobile = site
        elif nearest_branch is None or dist < nearest_branch.distance_km:
            nearest_branch = site

    return (nearest_branch, nearest_mobile)


def parse_nager_holidays(payload: Any) -> list[HolidayEvent]:
    """Parse Nager.Date Australian public holidays filtered to Queensland."""
    if not isinstance(payload, list):
        return []
    events: list[HolidayEvent] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        is_global = bool(item.get("global"))
        counties = item.get("counties") or []
        if not is_global and QLD_COUNTY_CODE not in counties:
            continue
        raw_date = _clean_str(item.get("date"))
        if not raw_date:
            continue
        try:
            start = date.fromisoformat(raw_date)
        except ValueError:
            continue
        name = (
            _clean_str(item.get("localName"))
            or _clean_str(item.get("name"))
            or "Public Holiday"
        )
        events.append(
            HolidayEvent(
                name=name,
                start_date=start,
                end_date=start + timedelta(days=1),
                kind="public",
                description="Queensland public holiday",
            )
        )
    events.sort(key=lambda ev: (ev.start_date, ev.name))
    return events


def _parse_ics_date(raw: str) -> date | None:
    """Parse an ICS DATE or DATE-TIME value (e.g. ``20260403``)."""
    digits = raw.strip().split("T", 1)[0].replace("-", "")
    if len(digits) < 8 or not digits[:8].isdigit():
        return None
    try:
        return date(int(digits[0:4]), int(digits[4:6]), int(digits[6:8]))
    except ValueError:
        return None


def parse_school_holidays_ics(ics_text: str) -> list[HolidayEvent]:
    """Parse QLD Department of Education school holidays ICS into events."""
    unfolded = re.sub(r"\r?\n[ \t]", "", ics_text)
    events: list[HolidayEvent] = []
    in_event = False
    summary = ""
    description = ""
    dtstart: date | None = None
    dtend: date | None = None

    for raw_line in unfolded.splitlines():
        line = raw_line.strip()
        if line == "BEGIN:VEVENT":
            in_event = True
            summary = ""
            description = ""
            dtstart = None
            dtend = None
            continue
        if line == "END:VEVENT":
            if (
                in_event
                and summary
                and "school holiday" in summary.lower()
                and dtstart is not None
            ):
                end = (
                    dtend
                    if dtend is not None and dtend > dtstart
                    else dtstart + timedelta(days=1)
                )
                events.append(
                    HolidayEvent(
                        name=summary,
                        start_date=dtstart,
                        end_date=end,
                        kind="school",
                        description=description,
                    )
                )
            in_event = False
            continue
        if not in_event or ":" not in line:
            continue
        prop, value = line.split(":", 1)
        prop_name = prop.split(";", 1)[0].upper()
        if prop_name == "SUMMARY":
            summary = value.replace("\\,", ",").replace("\\n", " ").strip()
        elif prop_name == "DESCRIPTION":
            description = value.replace("\\,", ",").replace("\\n", " ").strip()
        elif prop_name == "DTSTART":
            dtstart = _parse_ics_date(value)
        elif prop_name == "DTEND":
            dtend = _parse_ics_date(value)

    events.sort(key=lambda ev: (ev.start_date, ev.name))
    return events
