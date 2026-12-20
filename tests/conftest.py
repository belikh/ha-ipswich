"""Shared synthetic fixtures for Ipswich City Council integration tests."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.ipswich.models import (
    AirQualityReading,
    BushfireWarning,
    CapitalProject,
    CommunityData,
    CouncilOutage,
    DamLevel,
    DisasterBulletin,
    DisasterOperation,
    EmergencyData,
    EnvironmentData,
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

# Generic Ipswich CBD coordinates (no personal address or home location).
IPSWICH_LAT = -27.614
IPSWICH_LON = 152.760


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable custom integrations for all Home Assistant tests."""
    yield


@pytest.fixture
def ims_road_double_encoded() -> str:
    inner = {
        "type": "FeatureCollection",
        "published": "2026-12-20T01:56:57Z",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [152.765, -27.618]},
                "properties": {
                    "id": "IMS-100",
                    "title": "Limestone St water over road",
                    "road": "Limestone Street",
                    "suburb": "Ipswich",
                    "status": "Active",
                    "event_type": "Flooding",
                    "reason": "Flash flooding",
                    "impact": "Road closed",
                    "description": "Closed due to localised flooding.",
                },
            },
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [153.200, -27.900]},
                "properties": {"id": "IMS-FAR", "title": "Far away closure"},
            },
        ],
    }
    return json.dumps(inner)


@pytest.fixture
def tmr_road_double_encoded() -> str:
    inner = [
        {
            "type": "Feature",
            "geometry": {
                "type": "GeometryCollection",
                "geometries": [
                    {
                        "type": "LineString",
                        "coordinates": [[152.760, -27.614], [152.762, -27.616]],
                    },
                    {
                        "type": "Point",
                        "coordinates": [152.770, -27.612],
                    },
                ],
            },
            "properties": {
                "id": 900001,
                "status": "Published",
                "event_type": "Roadworks",
                "event_subtype": "Planned roadworks",
                "description": "Warrego Hwy lane works",
                "advice": "Reduced speed limit",
                "last_updated": "2026-12-20T01:00:00+10:00",
                "impact": {
                    "impact_type": "Lanes affected",
                    "delay": "Minor delays",
                },
                "road_summary": {
                    "road_name": "Warrego Highway",
                    "locality": "Riverview",
                },
            },
        }
    ]
    return json.dumps(inner)


@pytest.fixture
def disaster_roads_payload() -> dict:
    return {
        "date": "2026-12-20T01:56:58Z",
        "data": {
            "roadClosures": [
                {
                    "id": "RC-42",
                    "title": "Brisbane Rd partial closure",
                    "road": "Brisbane Road",
                    "suburb": "Booval",
                    "status": "Open with caution",
                    "reason": "Fallen tree",
                    "latitude": -27.616,
                    "longitude": 152.785,
                }
            ]
        },
    }


@pytest.fixture
def qfd_bushfire_payload() -> dict:
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [152.750, -27.650],
                            [152.760, -27.650],
                            [152.760, -27.660],
                            [152.750, -27.660],
                            [152.750, -27.650],
                        ]
                    ],
                },
                "properties": {
                    "OBJECTID": 10,
                    "UniqueID": "WARN-IP-1",
                    "WarningTitle": "ADVICE - Yamanto grass fire",
                    "WarningLevel": "Advice",
                    "CallToAction": "Stay Informed",
                    "WarningText": "Smoke in the area.",
                },
            },
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [146.78, -19.27]},
                "properties": {
                    "UniqueID": "WARN-TSV-1",
                    "WarningTitle": "AVOID SMOKE - Townsville",
                    "WarningLevel": "Advice",
                },
            },
        ],
    }


@pytest.fixture
def evacuation_centres_payload() -> dict:
    return {
        "date": "2026-12-20T01:57:01Z",
        "data": {
            "centersStatus": [
                {"id": "EV-1", "status": "Open"},
                {"id": "EV-2", "status": "Closed"},
            ],
            "centers": [
                {
                    "id": "EV-1",
                    "name": "Ipswich Civic Centre",
                    "suburb": "Ipswich",
                    "address": "45 Roderick Street",
                    "capacity": "250",
                    "latitude": -27.615,
                    "longitude": 152.761,
                },
                {
                    "id": "EV-2",
                    "name": "Springfield Hall",
                    "suburb": "Springfield",
                    "latitude": -27.665,
                    "longitude": 152.915,
                },
            ],
        },
    }


@pytest.fixture
def energex_outages_payload() -> dict:
    return {
        "date": "2026-12-20T01:55:51Z",
        "data": [
            {
                "event": "INCD-OTHER",
                "council": "Logan City",
                "suburb": "MARSDEN",
                "customersAffected": "325",
                "status": "Awaiting",
                "cause": "Vehicle",
                "restoreTime": "2026-12-20T13:00:00+10:00",
                "streets": ["MAIN ST"],
            },
            {
                "event": "INCD-IP-1",
                "council": "Ipswich City",
                "suburb": "BUNDAMBA",
                "customersAffected": "120",
                "status": "In Progress",
                "cause": "Storm damage",
                "restoreTime": "2026-12-20T14:00:00+10:00",
                "streets": ["MINING ST", "QUEEN ST"],
            },
            {
                "event": "INCD-IP-2",
                "council": "ipswich city",
                "suburb": "GOODNA",
                "customersAffected": "45",
                "status": "Dispatched",
                "cause": "Equipment fault",
                "restoreTime": "2026-12-20T15:00:00+10:00",
                "streets": [],
            },
        ],
    }


@pytest.fixture
def fire_danger_v2_payload() -> dict:
    return {
        "published": "2026-12-20T01:20:32Z",
        "data": {
            "QLD_FW015": {
                "districtName": "Southeast Coast",
                "forecasts": [
                    {
                        "date": "2026-12-20",
                        "rating": "Moderate",
                        "toban": "Unknown",
                    }
                ],
            }
        },
    }


@pytest.fixture
def fire_danger_v1_payload() -> dict:
    return {
        "published": "2026-12-20T01:25:52Z",
        "data": {
            "QLD_15": {
                "districtName": "Southeast Coast",
                "daysOfWeek": "Sunday",
                "rating": "Moderate",
                "toban": "No",
            }
        },
    }


@pytest.fixture
def bom_warnings_rss_xml() -> str:
    return """<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0">
  <channel>
    <title>Weather Warnings for Queensland</title>
    <item>
      <title>20/10:12 EST Heatwave Warning (QLD)</title>
      <link>https://www.bom.gov.au/qld/warnings/heatwave.shtml</link>
      <pubDate>Sun, 20 Dec 2026 00:12:08 GMT</pubDate>
      <guid>warn-heatwave-1</guid>
    </item>
  </channel>
</rss>"""


@pytest.fixture
def bom_amberley_payload() -> dict:
    return {
        "observations": {
            "header": [{"name": "Amberley"}],
            "data": [
                {
                    "name": "Amberley",
                    "aifstime_utc": "20261220013000",
                    "lat": -27.6,
                    "lon": 152.7,
                    "air_temp": 23.2,
                    "apparent_t": 22.2,
                    "rel_hum": 72,
                    "wind_dir": "S",
                    "wind_spd_kmh": 20,
                    "gust_kmh": 28,
                    "press": 1020.0,
                    "rain_trace": "1.4",
                }
            ],
        }
    }


@pytest.fixture
def desi_air_quality_xml() -> str:
    return (
        '<?xml version="1.0"?>\n'
        '<airdata provider="DESI" state="Queensland">\n'
        '  <category name="Air Quality" measurementhour="11"'
        ' measurementdate="2026-12-20">\n'
        '    <region name="South East Queensland">\n'
        '      <station name="Mutdapilly"'
        ' information="https://apps.des.qld.gov.au/air-quality/stations/?station=mut"'
        ' longitude="152.6509" latitude="-27.7528"'
        ' measurementhour="11" measurementdate="2026-12-20">\n'
        '        <measurement name="Particle PM2.5" rating_name="Good"'
        ' rating="2" index="40.0">8.0</measurement>\n'
        '        <measurement name="Particle PM10" rating_name="Good"'
        ' rating="2" index="35.0">17.5</measurement>\n'
        "      </station>\n"
        '      <station name="Raceview"'
        ' information="https://apps.des.qld.gov.au/air-quality/stations/?station=rac"'
        ' longitude="152.7862" latitude="-27.6448"'
        ' measurementhour="11" measurementdate="2026-12-20">\n'
        '        <measurement name="Ozone" rating_name="Very Good"'
        ' rating="1" index="27.7">0.018</measurement>\n'
        '        <measurement name="Visibility" rating_name="Very Good"'
        ' rating="1" index="3.4">8</measurement>\n'
        '        <measurement name="Sulfur dioxide" rating_name="Very Good"'
        ' rating="1" index="1.3">0.001</measurement>\n'
        '        <measurement name="Nitrogen dioxide" rating_name="Very Good"'
        ' rating="1" index="1.2">0.001</measurement>\n'
        '        <measurement name="Particle PM10" rating_name="Very Good"'
        ' rating="1" index="17.8">8.9</measurement>\n'
        '        <measurement name="Particle PM2.5" rating_name="Very Good"'
        ' rating="1" index="15.5">3.1</measurement>\n'
        "      </station>\n"
        "    </region>\n"
        "  </category>\n"
        "</airdata>"
    )


@pytest.fixture
def seqwater_table_html() -> str:
    return (
        "<table><tbody>"
        '<tr><td><a href="/dams/wivenhoe">Wivenhoe</a>'
        '<a class="historical-link" href="/historic-dam-levels#source=490">'
        "Historical levels</a></td>"
        '<td class="volume supply">1, 165, 240 ML</td>'
        '<td class="volume">968, 151 ML</td>'
        '<td class="percent">83.1%</td>'
        '<td class="observation">11:00am 20/12/2026</td></tr>'
        '<tr><td><a href="/dams/somerset">Somerset</a>'
        '<a class="historical-link" href="/historic-dam-levels#source=491">'
        "Historical levels</a></td>"
        '<td class="volume supply">379, 849 ML</td>'
        '<td class="volume">303, 627 ML</td>'
        '<td class="percent">79.9%</td>'
        '<td class="observation">11:00am 20/12/2026</td></tr>'
        '<tr><td><a href="/dams/moogerah">Moogerah</a>'
        '<a class="historical-link" href="/historic-dam-levels#source=126">'
        "Historical levels</a></td>"
        '<td class="volume supply">83, 765 ML</td>'
        '<td class="volume">85, 944 ML</td>'
        '<td class="percent">102.6%</td>'
        '<td class="observation">11:00am 20/12/2026</td></tr>'
        '<tr><td><a href="/dams/atkinson">Atkinson</a>'
        '<a class="historical-link" href="/historic-dam-levels#source=120">'
        "Historical levels</a></td>"
        '<td class="volume supply">30, 401 ML</td>'
        '<td class="volume">18, 517 ML</td>'
        '<td class="percent">60.9%</td>'
        '<td class="observation">10:50am 20/12/2026</td></tr>'
        '<tr><td><a href="/dams/lake-manchester">Lake Manchester</a>'
        '<a class="historical-link" href="/historic-dam-levels#source=125">'
        "Historical levels</a></td>"
        '<td class="volume supply">26, 217 ML</td>'
        '<td class="volume">23, 555 ML</td>'
        '<td class="percent">89.8%</td>'
        '<td class="observation">11:00am 20/12/2026</td></tr>'
        "</tbody></table>"
    )


@pytest.fixture
def sample_emergency_data() -> EmergencyData:
    return EmergencyData(
        bushfire_warnings=(
            BushfireWarning(
                unique_id="WARN-IP-1",
                title="ADVICE - Yamanto fire",
                level="Advice",
                call_to_action="Stay Informed",
                text="Smoke visible.",
                latitude=-27.655,
                longitude=152.755,
                distance_km=4.59,
            ),
        ),
        road_incidents=(
            RoadIncident(
                incident_id="IMS-100",
                source="ims_road",
                title="Limestone St water over road",
                road="Limestone Street",
                suburb="Ipswich",
                status="Active",
                reason="Flash flooding",
                event_type="Flooding",
                impact_type="Road closed",
                delay="Closed",
                description="Flooding across lanes.",
                advice="Avoid area.",
                latitude=-27.618,
                longitude=152.765,
                distance_km=0.66,
            ),
            RoadIncident(
                incident_id="900001",
                source="tmr_road",
                title="Warrego Hwy roadworks",
                road="Warrego Highway",
                suburb="Riverview",
                status="Published",
                reason="Planned roadworks",
                event_type="Roadworks",
                impact_type="Lanes affected",
                delay="Minor delays",
                description="Night works.",
                advice="Slow down.",
                latitude=-27.612,
                longitude=152.770,
                distance_km=1.01,
            ),
        ),
        evacuation_centres=(
            EvacuationCentre(
                centre_id="EV-1",
                name="Ipswich Civic Centre",
                suburb="Ipswich",
                address="45 Roderick Street",
                status="Open",
                capacity="250",
                details=None,
                latitude=-27.615,
                longitude=152.761,
                distance_km=0.15,
            ),
            EvacuationCentre(
                centre_id="EV-2",
                name="Springfield Hall",
                suburb="Springfield",
                address="100 Main Street",
                status="Closed",
                capacity="150",
                details=None,
                latitude=-27.665,
                longitude=152.915,
                distance_km=16.3,
            ),
        ),
        council_outages=(
            CouncilOutage(
                outage_id="CO-1",
                title="Pump station outage",
                outage_type="Water",
                status="Active",
                description="Backup running.",
                latitude=-27.620,
                longitude=152.758,
                distance_km=0.70,
            ),
        ),
        power_outages=(
            PowerOutage(
                event_id="INCD-IP-1",
                suburb="BUNDAMBA",
                cause="Storm damage",
                status="In Progress",
                customers_affected=120,
                restore_time="2026-12-20T14:00:00+10:00",
                streets=("MINING ST",),
            ),
            PowerOutage(
                event_id="INCD-IP-2",
                suburb="GOODNA",
                cause="Fault",
                status="Dispatched",
                customers_affected=45,
                restore_time="2026-12-20T15:00:00+10:00",
            ),
        ),
        bulletins=(
            DisasterBulletin(
                bulletin_id="B-1",
                title="Severe thunderstorm watch",
                message="Prepare loose items.",
                published="2026-12-20T01:00:00Z",
            ),
        ),
        operations=(
            DisasterOperation(
                operation_id="OP-1",
                name="Severe Weather",
                status="Active",
                level="Lean Forward",
            ),
        ),
        school_closures=(
            SchoolClosure(
                school_name="Example State School",
                suburb="Ipswich",
                lga="Ipswich City",
                status="Closed",
                reason="Flooded access",
            ),
        ),
        fire_danger=FireDangerRating(
            district_code="QLD_FW015",
            district_name="Southeast Coast",
            rating="High",
            toban="Yes",
            forecast_date="2026-12-20",
            published="2026-12-20T01:20:32Z",
        ),
        weather_warnings=(
            WeatherWarning(
                title="Heatwave Warning (QLD)",
                link="https://www.bom.gov.au/qld/warnings/heatwave.shtml",
                published="Sun, 20 Dec 2026 00:12:08 GMT",
                guid="hw-1",
            ),
        ),
    )


@pytest.fixture
def sample_environment_data() -> EnvironmentData:
    return EnvironmentData(
        weather=WeatherObservation(
            station_name="Amberley",
            latitude=-27.6,
            longitude=152.7,
            observed_at=datetime(2026, 12, 20, 1, 30, tzinfo=UTC),
            air_temp=23.2,
            apparent_temp=22.2,
            rel_humidity=72,
            wind_dir="S",
            wind_speed_kmh=20,
            wind_gust_kmh=28,
            pressure_hpa=1020.0,
            rain_trace_mm=1.4,
        ),
        air_quality=AirQualityReading(
            station_name="Raceview",
            station_url="https://apps.des.qld.gov.au/air-quality/stations/?station=rac",
            latitude=-27.6448,
            longitude=152.7862,
            distance_km=4.28,
            measured_at="2026-12-20T11:00:00+10:00",
            overall_rating="Very Good",
            overall_index=27.7,
            pm25=3.1,
            pm25_rating="Very Good",
            pm10=8.9,
            pm10_rating="Very Good",
            ozone=0.018,
            no2=0.001,
            so2=0.001,
            visibility_km=8.0,
        ),
        dams={
            "wivenhoe": DamLevel(
                "wivenhoe",
                "Wivenhoe",
                83.1,
                968151.0,
                1165240.0,
                "11:00am 20/12/2026",
                "490",
            ),
            "somerset": DamLevel(
                "somerset",
                "Somerset",
                79.9,
                303627.0,
                379849.0,
                "11:00am 20/12/2026",
                "491",
            ),
            "moogerah": DamLevel(
                "moogerah",
                "Moogerah",
                102.6,
                85944.0,
                83765.0,
                "11:00am 20/12/2026",
                "126",
            ),
            "atkinson": DamLevel(
                "atkinson",
                "Atkinson",
                60.9,
                18517.0,
                30401.0,
                "10:50am 20/12/2026",
                "120",
            ),
            "lake_manchester": DamLevel(
                "lake_manchester",
                "Lake Manchester",
                89.8,
                23555.0,
                26217.0,
                "11:00am 20/12/2026",
                "125",
            ),
        },
    )


@pytest.fixture
def sample_community_data() -> CommunityData:
    return CommunityData(
        capital_projects=(
            CapitalProject(
                project_id="10",
                title="Redbank Plains Rd Upgrade",
                suburb="Redbank Plains",
                reference="INF02414",
                phase="Under Construction",
                status="Partially complete.",
                description="Four-lane upgrade.",
                major_project=True,
                managed_by="Capital Delivery",
                divisions=("Division 1",),
                latitude=-27.64,
                longitude=152.86,
                distance_km=10.2,
            ),
            CapitalProject(
                project_id="2",
                title="Limestone Park Netball Rails",
                suburb="Ipswich",
                reference="CCC00083",
                phase="Historic",
                status="Completed.",
                description="Handrails installed.",
                major_project=False,
                managed_by="Capital Delivery",
                divisions=("Division 3",),
                latitude=-27.627,
                longitude=152.766,
                distance_km=1.6,
            ),
        ),
        nearest_branch_library=LibrarySite(
            name="Ipswich Central Library",
            site_type="Branch",
            location="40 South Street, Ipswich",
            latitude=-27.614,
            longitude=152.760,
            distance_km=0.1,
        ),
        nearest_mobile_library=LibrarySite(
            name="Booval",
            site_type="Mobile",
            location="Cole Street Booval",
            latitude=-27.615,
            longitude=152.791,
            distance_km=3.1,
        ),
        public_holidays=(
            HolidayEvent(
                name="Easter Monday",
                start_date=date(2026, 4, 6),
                end_date=date(2026, 4, 7),
                kind="public",
                description="Queensland public holiday",
            ),
            HolidayEvent(
                name="Anzac Day",
                start_date=date(2026, 4, 25),
                end_date=date(2026, 4, 26),
                kind="public",
                description="Queensland public holiday",
            ),
        ),
        school_holidays=(
            HolidayEvent(
                name="Autumn school holidays",
                start_date=date(2026, 4, 3),
                end_date=date(2026, 4, 19),
                kind="school",
                description="State school holiday period",
            ),
            HolidayEvent(
                name="Winter school holidays",
                start_date=date(2026, 6, 27),
                end_date=date(2026, 7, 13),
                kind="school",
                description="State school holiday period",
            ),
        ),
    )


def build_mock_client(
    emergency: EmergencyData,
    environment: EnvironmentData,
    community: CommunityData,
) -> MagicMock:
    """Create a MagicMock IpswichClient returning fixture domain objects."""
    client = MagicMock()
    client.fetch_bushfire_warnings = AsyncMock(
        return_value=list(emergency.bushfire_warnings)
    )
    client.fetch_road_incidents = AsyncMock(return_value=list(emergency.road_incidents))
    client.fetch_evacuation_centres = AsyncMock(
        return_value=list(emergency.evacuation_centres)
    )
    client.fetch_council_outages = AsyncMock(
        return_value=list(emergency.council_outages)
    )
    client.fetch_power_outages = AsyncMock(return_value=list(emergency.power_outages))
    client.fetch_bulletins = AsyncMock(return_value=list(emergency.bulletins))
    client.fetch_operations = AsyncMock(return_value=list(emergency.operations))
    client.fetch_school_closures = AsyncMock(
        return_value=list(emergency.school_closures)
    )
    client.fetch_fire_danger_rating = AsyncMock(return_value=emergency.fire_danger)
    client.fetch_weather_warnings = AsyncMock(
        return_value=list(emergency.weather_warnings)
    )
    client.fetch_weather_observation = AsyncMock(return_value=environment.weather)
    client.fetch_air_quality = AsyncMock(return_value=environment.air_quality)
    client.fetch_dam_levels = AsyncMock(return_value=dict(environment.dams))
    client.fetch_capital_projects = AsyncMock(
        return_value=list(community.capital_projects)
    )
    client.fetch_libraries = AsyncMock(
        return_value=(
            community.nearest_branch_library,
            community.nearest_mobile_library,
        )
    )
    client.fetch_public_holidays = AsyncMock(
        return_value=list(community.public_holidays)
    )
    client.fetch_school_holidays = AsyncMock(
        return_value=list(community.school_holidays)
    )
    return client
