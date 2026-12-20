"""Tests for pure upstream payload parsers."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from custom_components.ipswich.parsers import (
    decode_possibly_double_json,
    parse_air_quality_xml,
    parse_bom_observation,
    parse_bom_warnings_rss,
    parse_bushfire_warnings,
    parse_capital_projects,
    parse_council_outages,
    parse_disaster_bulletins,
    parse_disaster_operations,
    parse_disaster_roads,
    parse_energex_outages,
    parse_evacuation_centres,
    parse_fire_danger_rating,
    parse_ims_road_incidents,
    parse_libraries_geojson,
    parse_nager_holidays,
    parse_school_closures,
    parse_school_holidays_ics,
    parse_seqwater_dams_html,
    parse_tmr_road_incidents,
)
from tests.conftest import IPSWICH_LAT, IPSWICH_LON


def test_decode_possibly_double_json() -> None:
    assert decode_possibly_double_json('{"a": 1}') == {"a": 1}
    assert decode_possibly_double_json('"{\\"a\\": 2}"') == {"a": 2}
    assert decode_possibly_double_json("{bad json") is None
    assert decode_possibly_double_json("   ") is None
    assert decode_possibly_double_json({"direct": True}) == {"direct": True}


def test_parse_ims_road_incidents(ims_road_double_encoded) -> None:
    items = parse_ims_road_incidents(
        ims_road_double_encoded, IPSWICH_LAT, IPSWICH_LON, 5.0
    )
    assert len(items) == 1
    assert items[0].incident_id == "IMS-100"
    assert items[0].source == "ims_road"
    assert items[0].event_type == "Flooding"
    assert items[0].suburb == "Ipswich"


def test_parse_tmr_road_incidents(tmr_road_double_encoded) -> None:
    items = parse_tmr_road_incidents(
        tmr_road_double_encoded, IPSWICH_LAT, IPSWICH_LON, 5.0
    )
    assert len(items) == 1
    assert items[0].incident_id == "900001"
    assert items[0].source == "tmr_road"
    assert items[0].latitude == pytest.approx(-27.612)
    assert items[0].longitude == pytest.approx(152.770)
    assert items[0].delay == "Minor delays"


def test_parse_disaster_roads(disaster_roads_payload) -> None:
    items = parse_disaster_roads(disaster_roads_payload, IPSWICH_LAT, IPSWICH_LON, 5.0)
    assert len(items) == 1
    assert items[0].incident_id == "RC-42"
    assert items[0].source == "disaster_roads"
    assert items[0].reason == "Fallen tree"


def test_parse_bushfire_warnings(qfd_bushfire_payload) -> None:
    items = parse_bushfire_warnings(
        qfd_bushfire_payload, IPSWICH_LAT, IPSWICH_LON, 25.0
    )
    assert len(items) == 1
    assert items[0].unique_id == "WARN-IP-1"
    assert items[0].level == "Advice"
    assert 4.0 < items[0].distance_km < 5.0


def test_parse_evacuation_centres(evacuation_centres_payload) -> None:
    items = parse_evacuation_centres(
        evacuation_centres_payload, IPSWICH_LAT, IPSWICH_LON
    )
    assert len(items) == 2
    assert items[0].name == "Ipswich Civic Centre"
    assert items[0].status == "Open"
    assert items[1].status == "Closed"


def test_parse_council_outages() -> None:
    payload = {
        "data": {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [152.762, -27.616]},
                    "properties": {"id": "O1", "title": "Main break", "status": "Open"},
                },
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [153.5, -28.5]},
                    "properties": {"id": "O2", "title": "Out of radius"},
                },
            ],
        }
    }
    items = parse_council_outages(payload, IPSWICH_LAT, IPSWICH_LON, 5.0)
    assert len(items) == 1
    assert items[0].outage_id == "O1"


def test_parse_energex_outages_filters_ipswich(energex_outages_payload) -> None:
    items = parse_energex_outages(energex_outages_payload)
    assert [o.event_id for o in items] == ["INCD-IP-1", "INCD-IP-2"]
    assert items[0].customers_affected == 120
    assert items[0].streets == ("MINING ST", "QUEEN ST")


def test_parse_bulletins_and_operations() -> None:
    bulletins = parse_disaster_bulletins(
        {"data": [{"id": "B1", "title": "Storm Alert", "body": "Take care"}]}
    )
    assert len(bulletins) == 1
    assert bulletins[0].title == "Storm Alert"

    ops = parse_disaster_operations(
        {"data": [{"id": "OP1", "name": "Flood Event", "activationLevel": "Stand Up"}]}
    )
    assert len(ops) == 1
    assert ops[0].level == "Stand Up"


def test_parse_school_closures_filters_lga() -> None:
    payload = {
        "data": [
            {
                "validAt": "2026-12-20T00:00:00Z",
                "closures": [
                    {
                        "schoolName": "Ipswich SS",
                        "lga": "Ipswich City",
                        "status": "Closed",
                    },
                    {
                        "schoolName": "Brisbane SS",
                        "lga": "Brisbane City",
                        "status": "Closed",
                    },
                ],
            }
        ]
    }
    items = parse_school_closures(payload)
    assert [item.school_name for item in items] == ["Ipswich SS"]


def test_parse_fire_danger_rating_merges_v1_toban(
    fire_danger_v2_payload, fire_danger_v1_payload
) -> None:
    fdr = parse_fire_danger_rating(fire_danger_v2_payload, fire_danger_v1_payload)
    assert fdr is not None
    assert fdr.district_code == "QLD_FW015"
    assert fdr.rating == "Moderate"
    assert fdr.toban == "No"


def test_parse_fire_danger_rating_v1_only(fire_danger_v1_payload) -> None:
    fdr = parse_fire_danger_rating(None, fire_danger_v1_payload)
    assert fdr is not None
    assert fdr.rating == "Moderate"
    assert fdr.toban == "No"


def test_parse_bom_warnings_rss_and_rejects_dtd(bom_warnings_rss_xml) -> None:
    items = parse_bom_warnings_rss(bom_warnings_rss_xml)
    assert len(items) == 1
    assert items[0].title == "20/10:12 EST Heatwave Warning (QLD)"
    with pytest.raises(ValueError, match="DTD"):
        parse_bom_warnings_rss("<!DOCTYPE foo><rss/>")


def test_parse_bom_observation(bom_amberley_payload) -> None:
    obs = parse_bom_observation(bom_amberley_payload)
    assert obs is not None
    assert obs.station_name == "Amberley"
    assert obs.air_temp == 23.2
    assert obs.rain_trace_mm == 1.4
    assert obs.observed_at == datetime(2026, 12, 20, 1, 30, tzinfo=UTC)


def test_parse_bom_observation_handles_dash_rain_trace() -> None:
    payload = {"observations": {"data": [{"name": "Amberley", "rain_trace": "-"}]}}
    obs = parse_bom_observation(payload)
    assert obs is not None
    assert obs.rain_trace_mm is None


def test_parse_air_quality_xml_picks_nearest(desi_air_quality_xml) -> None:
    reading = parse_air_quality_xml(desi_air_quality_xml, IPSWICH_LAT, IPSWICH_LON)
    assert reading is not None
    assert reading.station_name == "Raceview"
    assert reading.pm25 == 3.1
    assert reading.pm10 == 8.9
    assert reading.overall_rating == "Very Good"
    assert reading.overall_index == 27.7
    assert reading.measured_at == "2026-12-20T11:00:00+10:00"
    with pytest.raises(ValueError, match="entity"):
        parse_air_quality_xml('<!ENTITY x "y"><airdata/>', IPSWICH_LAT, IPSWICH_LON)


def test_parse_seqwater_dams_table_and_fallback(seqwater_table_html) -> None:
    dams = parse_seqwater_dams_html(seqwater_table_html)
    assert set(dams) == {
        "wivenhoe",
        "somerset",
        "moogerah",
        "atkinson",
        "lake_manchester",
    }
    assert dams["wivenhoe"].percentage == 83.1
    assert dams["wivenhoe"].volume_ml == 968151.0
    assert dams["wivenhoe"].capacity_ml == 1165240.0
    assert dams["wivenhoe"].source_id == "490"
    assert dams["wivenhoe"].last_updated == "11:00am 20/12/2026"

    fallback_html = """<ul><li>
      <div class="dam-levels-list__name">Wivenhoe</div>
      <div class="dam-levels-list__current-percentage">82.5%</div>
      <a href="/dam-levels#source=490">History</a>
    </li></ul>"""
    fallback = parse_seqwater_dams_html(fallback_html)
    assert fallback["wivenhoe"].percentage == 82.5
    assert fallback["wivenhoe"].source_id == "490"


def test_parse_capital_projects() -> None:
    payload = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [152.766, -27.627]},
                "properties": {
                    "ID": 2,
                    "SUBURB": "Ipswich",
                    "DIVISION 1": None,
                    "DIVISION 2": None,
                    "DIVISION 3": "T",
                    "DIVISION 4": None,
                    "PROJECT_NAME": "Netball Safety Rails",
                    "COUNCIL_REFERENCE": "CCC00083",
                    "MAJOR_PROJECT": "No",
                    "PHASE_OF_WORK": "Historic",
                    "PROJECT_STATUS": "Done",
                },
            },
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [153.5, -28.5]},
                "properties": {"ID": 99, "PROJECT_NAME": "Outside radius"},
            },
        ],
    }
    projects = parse_capital_projects(payload, IPSWICH_LAT, IPSWICH_LON, 5.0)
    assert len(projects) == 1
    assert projects[0].divisions == ("Division 3",)
    assert projects[0].major_project is False


def test_parse_libraries_geojson() -> None:
    payload = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [152.760, -27.614]},
                "properties": {
                    "LIBRARY": "Ipswich Central Library",
                    "TYPE": "Branch",
                    "LOCATION": "40 South Street, Ipswich",
                },
            },
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [152.791, -27.615]},
                "properties": {
                    "LIBRARY": "Booval",
                    "TYPE": "Mobile",
                    "LOCATION": "Cole Street Booval",
                },
            },
        ],
    }
    branch, mobile = parse_libraries_geojson(payload, IPSWICH_LAT, IPSWICH_LON)
    assert branch is not None and branch.name == "Ipswich Central Library"
    assert mobile is not None and mobile.name == "Booval"


def test_parse_nager_holidays_filters_qld() -> None:
    payload = [
        {"date": "2026-01-26", "localName": "Australia Day", "global": True},
        {
            "date": "2026-05-04",
            "localName": "Labour Day",
            "global": False,
            "counties": ["AU-QLD"],
        },
        {
            "date": "2026-11-03",
            "localName": "Melbourne Cup",
            "global": False,
            "counties": ["AU-VIC"],
        },
    ]
    events = parse_nager_holidays(payload)
    assert [ev.name for ev in events] == ["Australia Day", "Labour Day"]
    assert events[0].end_date == date(2026, 1, 27)


def test_parse_school_holidays_ics_unfolds_and_preserves_dtend() -> None:
    ics = (
        "BEGIN:VCALENDAR\r\n"
        "BEGIN:VEVENT\r\n"
        "SUMMARY:Autumn school\r\n"
        "  holidays\r\n"
        "DESCRIPTION:Line one\\, part two\r\n"
        "DTSTART;VALUE=DATE:20260403\r\n"
        "DTEND;VALUE=DATE:20260419\r\n"
        "END:VEVENT\r\n"
        "BEGIN:VEVENT\r\n"
        "SUMMARY:Australia Day Public Holiday\r\n"
        "DTSTART;VALUE=DATE:20260126\r\n"
        "DTEND;VALUE=DATE:20260127\r\n"
        "END:VEVENT\r\n"
        "BEGIN:VEVENT\r\n"
        "SUMMARY:Staff Development Day/Student Free Day\r\n"
        "DTSTART;VALUE=DATE:20260123\r\n"
        "DTEND;VALUE=DATE:20260124\r\n"
        "END:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )
    events = parse_school_holidays_ics(ics)
    assert len(events) == 1
    assert events[0].name == "Autumn school holidays"
    assert events[0].description == "Line one, part two"
    assert events[0].start_date == date(2026, 4, 3)
    assert events[0].end_date == date(2026, 4, 19)
