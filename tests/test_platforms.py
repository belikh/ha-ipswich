"""Lifecycle tests for sensors, binary sensors, calendars, geo, and diagnostics."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from unittest.mock import patch

from homeassistant.components.calendar import DOMAIN as CALENDAR_DOMAIN
from homeassistant.components.diagnostics import REDACTED
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    CONCENTRATION_MICROGRAMS_PER_CUBIC_METER,
    PERCENTAGE,
    STATE_OFF,
    STATE_ON,
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ipswich.binary_sensor import (
    COMMUNITY_BINARY_SENSORS,
    EMERGENCY_BINARY_SENSORS,
)
from custom_components.ipswich.calendar import (
    IpswichHolidaysCalendar,
    IpswichWasteCalendar,
)
from custom_components.ipswich.const import (
    CONF_BIN_DAY,
    CONF_RECYCLE_WEEK,
    CONF_ZONE,
    DOMAIN,
)
from custom_components.ipswich.diagnostics import async_get_config_entry_diagnostics
from custom_components.ipswich.models import RoadIncident
from custom_components.ipswich.sensor import (
    COMMUNITY_SENSORS,
    EMERGENCY_SENSORS,
    ENVIRONMENT_SENSORS,
)
from tests.conftest import IPSWICH_LAT, IPSWICH_LON, build_mock_client

_CLIENT_PATCH = "custom_components.ipswich.IpswichClient"
# Monday 2026-04-13 is 14 weeks after EPOCH (2026-01-05) -> WEEK 1,
# night before Tuesday bin day, inside Autumn school holidays (Apr 3..19).
_FIXED_NOW = datetime(2026, 4, 13, 18, 0, tzinfo=UTC)


async def _setup_entry(
    hass: HomeAssistant,
    sample_emergency_data,
    sample_environment_data,
    sample_community_data,
    *,
    bin_day: str = "",
    recycle_week: str = "",
) -> tuple[MockConfigEntry, object]:
    hass.states.async_set(
        "zone.home",
        "0",
        {"friendly_name": "Home", "latitude": IPSWICH_LAT, "longitude": IPSWICH_LON},
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="zone.home",
        title="Ipswich City Council (Home)",
        data={
            CONF_ZONE: "zone.home",
            CONF_BIN_DAY: bin_day,
            CONF_RECYCLE_WEEK: recycle_week,
        },
    )
    entry.add_to_hass(hass)
    client = build_mock_client(
        sample_emergency_data, sample_environment_data, sample_community_data
    )
    with (
        patch(_CLIENT_PATCH, return_value=client),
        patch(
            "custom_components.ipswich.sensor._today_local",
            return_value=date(2026, 4, 13),
        ),
        patch(
            "custom_components.ipswich.binary_sensor._today_local",
            return_value=date(2026, 4, 13),
        ),
        patch(
            "custom_components.ipswich.calendar._today_local",
            return_value=date(2026, 4, 13),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    return entry, client


async def test_setup_without_waste_and_unload(
    hass: HomeAssistant,
    sample_emergency_data,
    sample_environment_data,
    sample_community_data,
) -> None:
    entry, _ = await _setup_entry(
        hass, sample_emergency_data, sample_environment_data, sample_community_data
    )
    ent_reg = er.async_get(hass)
    entries = er.async_entries_for_config_entry(ent_reg, entry.entry_id)
    sensors = [e for e in entries if e.domain == "sensor"]
    binaries = [e for e in entries if e.domain == "binary_sensor"]
    calendars = [e for e in entries if e.domain == CALENDAR_DOMAIN]
    geo = [e for e in entries if e.domain == "geo_location"]

    assert len(sensors) == (
        len(EMERGENCY_SENSORS) + len(ENVIRONMENT_SENSORS) + len(COMMUNITY_SENSORS)
    )
    assert len(binaries) == (
        len(EMERGENCY_BINARY_SENSORS) + len(COMMUNITY_BINARY_SENSORS)
    )
    assert len(calendars) == 1
    assert len(geo) == 3  # 1 bushfire + 2 road incidents

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_sensors_and_units(
    hass: HomeAssistant,
    sample_emergency_data,
    sample_environment_data,
    sample_community_data,
) -> None:
    entry, _ = await _setup_entry(
        hass, sample_emergency_data, sample_environment_data, sample_community_data
    )
    ent_reg = er.async_get(hass)

    def _state(suffix: str):
        entity_id = ent_reg.async_get_entity_id(
            "sensor", DOMAIN, f"{entry.entry_id}_sensor_{suffix}"
        )
        assert entity_id is not None, f"Missing sensor_{suffix}"
        st = hass.states.get(entity_id)
        assert st is not None
        return st

    assert _state("bushfire_warnings").state == "1"
    assert _state("road_incidents").state == "2"
    assert _state("road_incidents").attributes["tmr_count"] == 1
    assert _state("evacuation_centres").state == "1"  # 1 open, 1 closed
    assert _state("council_outages").state == "1"
    assert _state("power_outages").state == "2"
    assert _state("power_outage_customers").state == "165"
    assert _state("disaster_bulletins").state == "1"
    assert _state("school_closures").state == "1"
    assert _state("ldcc_activation_level").state == "Lean Forward"
    assert _state("fire_danger_rating").state == "High"
    assert _state("fire_danger_rating").attributes["toban"] == "Yes"
    assert _state("weather_warnings").state == "1"

    temp = _state("temperature")
    assert temp.state == "23.2"
    assert temp.attributes[ATTR_UNIT_OF_MEASUREMENT] == UnitOfTemperature.CELSIUS
    assert _state("humidity").attributes[ATTR_UNIT_OF_MEASUREMENT] == PERCENTAGE
    assert (
        _state("wind_speed").attributes[ATTR_UNIT_OF_MEASUREMENT]
        == UnitOfSpeed.KILOMETERS_PER_HOUR
    )
    assert _state("pressure").attributes[ATTR_UNIT_OF_MEASUREMENT] == UnitOfPressure.HPA
    assert (
        _state("rain_since_9am").attributes[ATTR_UNIT_OF_MEASUREMENT]
        == UnitOfPrecipitationDepth.MILLIMETERS
    )
    assert _state("air_quality_rating").state == "Very Good"
    assert _state("air_quality_rating").attributes["station_name"] == "Raceview"
    assert (
        _state("pm25").attributes[ATTR_UNIT_OF_MEASUREMENT]
        == CONCENTRATION_MICROGRAMS_PER_CUBIC_METER
    )

    wivenhoe = _state("dam_wivenhoe")
    assert wivenhoe.state == "83.1"
    assert wivenhoe.attributes[ATTR_UNIT_OF_MEASUREMENT] == PERCENTAGE
    assert wivenhoe.attributes["capacity_ml"] == 1165240.0
    assert wivenhoe.attributes["volume_ml"] == 968151.0

    projects = _state("capital_projects")
    assert projects.state == "1"  # excludes Historic project
    assert projects.attributes["total_nearby"] == 2
    assert projects.attributes["historic"] == 1
    assert _state("nearest_branch_library").state == "Ipswich Central Library"
    assert _state("nearest_mobile_library").state == "Booval"


async def test_binary_sensors_and_manual_waste_entities(
    hass: HomeAssistant,
    sample_emergency_data,
    sample_environment_data,
    sample_community_data,
) -> None:
    entry, _ = await _setup_entry(
        hass,
        sample_emergency_data,
        sample_environment_data,
        sample_community_data,
        bin_day="TUESDAY",
        recycle_week="WEEK 1",
    )
    ent_reg = er.async_get(hass)

    def _bin_state(suffix: str):
        entity_id = ent_reg.async_get_entity_id(
            "binary_sensor", DOMAIN, f"{entry.entry_id}_binary_{suffix}"
        )
        assert entity_id is not None, f"Missing binary_{suffix}"
        st = hass.states.get(entity_id)
        assert st is not None
        return st

    assert _bin_state("bushfire_warning_nearby").state == STATE_ON
    assert _bin_state("road_incidents_nearby").state == STATE_ON
    assert _bin_state("flooded_roads_nearby").state == STATE_ON
    assert _bin_state("power_outage_active").state == STATE_ON
    assert _bin_state("evacuation_centres_open").state == STATE_ON
    assert _bin_state("school_closures_active").state == STATE_ON
    assert _bin_state("weather_warning_active").state == STATE_ON
    assert _bin_state("fire_ban_active").state == STATE_ON

    # On 2026-04-13: not a public holiday, inside Autumn school holidays,
    # night before Tuesday WEEK 1 recycling collection.
    assert _bin_state("qld_public_holiday").state == STATE_OFF
    assert _bin_state("qld_school_holidays").state == STATE_ON
    assert _bin_state("put_bins_out_tonight").state == STATE_ON
    assert _bin_state("recycling_out_tonight").state == STATE_ON
    assert _bin_state("organics_out_tonight").state == STATE_OFF

    next_bin_id = ent_reg.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_sensor_next_bin_collection"
    )
    assert next_bin_id is not None
    assert hass.states.get(next_bin_id).state == "2026-04-14"


async def test_calendars_use_brisbane_tz_and_exclusive_dtend(
    hass: HomeAssistant,
    sample_emergency_data,
    sample_environment_data,
    sample_community_data,
) -> None:
    entry, _ = await _setup_entry(
        hass,
        sample_emergency_data,
        sample_environment_data,
        sample_community_data,
        bin_day="TUESDAY",
        recycle_week="WEEK 1",
    )
    holidays_cal = IpswichHolidaysCalendar(entry.runtime_data.community, entry.entry_id)
    waste_cal = IpswichWasteCalendar(entry.runtime_data.community, entry.entry_id)

    # 2026-04-13T15:00:00Z is 2026-04-14T01:00:00+10:00 in Australia/Brisbane.
    start_utc = datetime(2026, 4, 13, 15, 0, tzinfo=UTC)
    end_utc = datetime(2026, 4, 14, 10, 0, tzinfo=UTC)
    waste_events = await waste_cal.async_get_events(hass, start_utc, end_utc)
    assert len(waste_events) == 1
    assert waste_events[0].start == date(2026, 4, 14)
    assert waste_events[0].end == date(2026, 4, 15)

    # Autumn school holidays span Apr 3..Apr 19 (exclusive end).
    holiday_events = await holidays_cal.async_get_events(
        hass,
        datetime(2026, 4, 5, 16, 0, tzinfo=UTC),  # Apr 6 AEST (Easter Monday)
        datetime(2026, 4, 6, 13, 0, tzinfo=UTC),  # Apr 6 AEST
    )
    assert [ev.summary for ev in holiday_events] == [
        "Autumn school holidays",
        "Easter Monday",
    ]
    assert holiday_events[0].end == date(2026, 4, 19)
    assert holiday_events[1].end == date(2026, 4, 7)


async def test_geo_location_deduplicates_sources_and_removes_stale(
    hass: HomeAssistant,
    sample_emergency_data,
    sample_environment_data,
    sample_community_data,
) -> None:
    same_id_roads = (
        RoadIncident(
            incident_id="SHARED-1",
            source="ims_road",
            title="Council road 1",
            road="Main St",
            suburb="Ipswich",
            status="Active",
            reason=None,
            event_type="Closure",
            impact_type=None,
            delay=None,
            description=None,
            advice=None,
            latitude=-27.614,
            longitude=152.760,
            distance_km=0.1,
        ),
        RoadIncident(
            incident_id="SHARED-1",
            source="tmr_road",
            title="TMR road 1",
            road="Warrego Hwy",
            suburb="Riverview",
            status="Published",
            reason=None,
            event_type="Roadworks",
            impact_type=None,
            delay=None,
            description=None,
            advice=None,
            latitude=-27.612,
            longitude=152.770,
            distance_km=1.0,
        ),
        RoadIncident(
            incident_id="BAD-COORD",
            source="ims_road",
            title="Bad coord",
            road=None,
            suburb=None,
            status=None,
            reason=None,
            event_type=None,
            impact_type=None,
            delay=None,
            description=None,
            advice=None,
            latitude=float("nan"),
            longitude=152.76,
            distance_km=0.5,
        ),
    )
    emergency = replace(
        sample_emergency_data,
        road_incidents=same_id_roads,
    )
    entry, _ = await _setup_entry(
        hass, emergency, sample_environment_data, sample_community_data
    )
    ent_reg = er.async_get(hass)
    geo_entries = [
        e
        for e in er.async_entries_for_config_entry(ent_reg, entry.entry_id)
        if e.domain == "geo_location"
    ]
    unique_ids = {e.unique_id for e in geo_entries}
    assert unique_ids == {
        f"{entry.entry_id}_geo_bushfire_WARN-IP-1",
        f"{entry.entry_id}_geo_road_ims_road_SHARED-1",
        f"{entry.entry_id}_geo_road_tmr_road_SHARED-1",
    }

    # Clear all incidents and confirm stale geo entities are removed.
    entry.runtime_data.emergency.async_set_updated_data(
        replace(emergency, bushfire_warnings=(), road_incidents=())
    )
    await hass.async_block_till_done()
    remaining = [
        e
        for e in er.async_entries_for_config_entry(ent_reg, entry.entry_id)
        if e.domain == "geo_location"
    ]
    assert remaining == []


async def test_diagnostics_redacts_pii(
    hass: HomeAssistant,
    sample_emergency_data,
    sample_environment_data,
    sample_community_data,
) -> None:
    entry, _ = await _setup_entry(
        hass, sample_emergency_data, sample_environment_data, sample_community_data
    )
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["coordinators"]["emergency"]["last_update_success"] is True

    road = diag["coordinators"]["emergency"]["data"]["road_incidents"][0]
    assert road["latitude"] == REDACTED
    assert road["longitude"] == REDACTED
    assert road["road"] == REDACTED

    centre = diag["coordinators"]["emergency"]["data"]["evacuation_centres"][0]
    assert centre["address"] == REDACTED
    assert centre["latitude"] == REDACTED
    assert centre["longitude"] == REDACTED

    weather = diag["coordinators"]["environment"]["data"]["weather"]
    assert weather["latitude"] == REDACTED
    assert weather["longitude"] == REDACTED
    assert weather["air_temp"] == 23.2
