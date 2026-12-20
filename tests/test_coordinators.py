"""Tests for tiered Ipswich DataUpdateCoordinators."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ipswich.client import IpswichApiError
from custom_components.ipswich.const import (
    CONF_BIN_DAY,
    CONF_BUSHFIRE_RADIUS_KM,
    CONF_COMMUNITY_INTERVAL_HOURS,
    CONF_EMERGENCY_INTERVAL_MIN,
    CONF_ENVIRONMENT_INTERVAL_MIN,
    CONF_RADIUS_KM,
    CONF_RECYCLE_WEEK,
    CONF_ZONE,
    DOMAIN,
)
from custom_components.ipswich.coordinator import (
    CommunityCoordinator,
    EmergencyCoordinator,
    EnvironmentCoordinator,
    get_entry_option,
    resolve_coordinates,
)
from tests.conftest import IPSWICH_LAT, IPSWICH_LON, build_mock_client


def _make_entry(hass: HomeAssistant, *, data=None, options=None) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Ipswich Test",
        data=data or {CONF_ZONE: "zone.home", CONF_RADIUS_KM: 5.0},
        options=options or {},
    )
    entry.add_to_hass(hass)
    return entry


def test_get_entry_option_prefers_options(hass: HomeAssistant) -> None:
    entry = _make_entry(
        hass,
        data={CONF_RADIUS_KM: 5.0, CONF_BUSHFIRE_RADIUS_KM: 25.0},
        options={CONF_RADIUS_KM: 12.0},
    )
    assert get_entry_option(entry, CONF_RADIUS_KM) == 12.0
    assert get_entry_option(entry, CONF_BUSHFIRE_RADIUS_KM) == 25.0
    assert get_entry_option(entry, "missing", "fallback") == "fallback"


def test_resolve_coordinates_zone_and_fallbacks(hass: HomeAssistant) -> None:
    hass.config.latitude = -27.5
    hass.config.longitude = 152.9
    entry = _make_entry(hass, data={CONF_ZONE: "zone.ipswich"})

    hass.states.async_set(
        "zone.ipswich", "0", {"latitude": IPSWICH_LAT, "longitude": IPSWICH_LON}
    )
    assert resolve_coordinates(hass, entry) == (IPSWICH_LAT, IPSWICH_LON)

    hass.states.async_set(
        "zone.ipswich", "0", {"latitude": "bad", "longitude": IPSWICH_LON}
    )
    assert resolve_coordinates(hass, entry) == (-27.5, 152.9)

    hass.states.async_remove("zone.ipswich")
    assert resolve_coordinates(hass, entry) == (-27.5, 152.9)


async def test_emergency_coordinator_partial_failure_preserves_previous(
    hass: HomeAssistant,
    sample_emergency_data,
    sample_environment_data,
    sample_community_data,
) -> None:
    entry = _make_entry(hass, options={CONF_EMERGENCY_INTERVAL_MIN: 15})
    client = build_mock_client(
        sample_emergency_data, sample_environment_data, sample_community_data
    )
    coordinator = EmergencyCoordinator(hass, entry, client)
    assert coordinator.update_interval == timedelta(minutes=15)

    first = await coordinator._async_update_data()
    coordinator.data = first
    assert len(first.road_incidents) == 2

    client.fetch_road_incidents = AsyncMock(side_effect=IpswichApiError("down"))
    client.fetch_power_outages = AsyncMock(return_value=[])
    second = await coordinator._async_update_data()
    assert len(second.road_incidents) == 2  # preserved from previous
    assert second.power_outages == ()  # updated from live success


async def test_emergency_coordinator_all_fail_raises(
    hass: HomeAssistant,
    sample_emergency_data,
    sample_environment_data,
    sample_community_data,
) -> None:
    entry = _make_entry(hass)
    client = build_mock_client(
        sample_emergency_data, sample_environment_data, sample_community_data
    )
    for attr in (
        "fetch_bushfire_warnings",
        "fetch_road_incidents",
        "fetch_evacuation_centres",
        "fetch_council_outages",
        "fetch_power_outages",
        "fetch_bulletins",
        "fetch_operations",
        "fetch_school_closures",
        "fetch_fire_danger_rating",
        "fetch_weather_warnings",
    ):
        setattr(client, attr, AsyncMock(side_effect=IpswichApiError("boom")))
    coordinator = EmergencyCoordinator(hass, entry, client)
    with pytest.raises(UpdateFailed, match="All Ipswich emergency"):
        await coordinator._async_update_data()


async def test_environment_coordinator_throttles_dams_6h(
    hass: HomeAssistant,
    sample_emergency_data,
    sample_environment_data,
    sample_community_data,
) -> None:
    entry = _make_entry(hass, options={CONF_ENVIRONMENT_INTERVAL_MIN: 30})
    client = build_mock_client(
        sample_emergency_data, sample_environment_data, sample_community_data
    )
    coordinator = EnvironmentCoordinator(hass, entry, client)
    assert coordinator.update_interval == timedelta(minutes=30)

    first = await coordinator._async_update_data()
    coordinator.data = first
    assert client.fetch_dam_levels.call_count == 1
    assert "wivenhoe" in first.dams

    second = await coordinator._async_update_data()
    assert client.fetch_dam_levels.call_count == 1
    assert "wivenhoe" in second.dams

    coordinator._last_dams_fetch = datetime.now(tz=UTC) - timedelta(hours=7)
    await coordinator._async_update_data()
    assert client.fetch_dam_levels.call_count == 2


async def test_environment_coordinator_partial_and_total_failure(
    hass: HomeAssistant,
    sample_emergency_data,
    sample_environment_data,
    sample_community_data,
) -> None:
    entry = _make_entry(hass)
    client = build_mock_client(
        sample_emergency_data, sample_environment_data, sample_community_data
    )
    coordinator = EnvironmentCoordinator(hass, entry, client)
    coordinator.data = await coordinator._async_update_data()

    client.fetch_weather_observation = AsyncMock(side_effect=IpswichApiError("down"))
    client.fetch_air_quality = AsyncMock(return_value=None)
    updated = await coordinator._async_update_data()
    assert updated.weather is not None  # preserved
    assert updated.air_quality is None  # succeeded

    client.fetch_air_quality = AsyncMock(side_effect=IpswichApiError("down"))
    client.fetch_dam_levels = AsyncMock(side_effect=IpswichApiError("down"))
    coordinator._last_dams_fetch = None
    with pytest.raises(UpdateFailed, match="All Ipswich environment"):
        await coordinator._async_update_data()


async def test_community_coordinator_waste_options_and_failures(
    hass: HomeAssistant,
    sample_emergency_data,
    sample_environment_data,
    sample_community_data,
) -> None:
    entry = _make_entry(
        hass,
        data={CONF_ZONE: "zone.home", CONF_BIN_DAY: "tuesday"},
        options={
            CONF_RECYCLE_WEEK: "week 1",
            CONF_COMMUNITY_INTERVAL_HOURS: 12,
        },
    )
    client = build_mock_client(
        sample_emergency_data, sample_environment_data, sample_community_data
    )
    coordinator = CommunityCoordinator(hass, entry, client)
    assert coordinator.update_interval == timedelta(hours=12)
    assert coordinator.bin_day == "TUESDAY"
    assert coordinator.recycle_week == "WEEK 1"

    first = await coordinator._async_update_data()
    coordinator.data = first
    assert first.nearest_branch_library is not None

    client.fetch_libraries = AsyncMock(side_effect=IpswichApiError("down"))
    second = await coordinator._async_update_data()
    assert second.nearest_branch_library is not None

    for attr in (
        "fetch_capital_projects",
        "fetch_libraries",
        "fetch_public_holidays",
        "fetch_school_holidays",
    ):
        setattr(client, attr, AsyncMock(side_effect=IpswichApiError("boom")))
    with pytest.raises(UpdateFailed, match="All Ipswich community"):
        await coordinator._async_update_data()
