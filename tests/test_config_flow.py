"""Tests for Ipswich City Council config, reconfigure, and options flows."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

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
from tests.conftest import IPSWICH_LAT, IPSWICH_LON


def _set_zone(hass: HomeAssistant, entity_id: str, name: str = "Home") -> None:
    hass.states.async_set(
        entity_id,
        "0",
        {
            "friendly_name": name,
            "latitude": IPSWICH_LAT,
            "longitude": IPSWICH_LON,
        },
    )


async def test_user_flow_creates_entry_without_waste(hass: HomeAssistant) -> None:
    _set_zone(hass, "zone.home", "Ipswich CBD")
    with patch(
        "custom_components.ipswich.async_setup_entry", new=AsyncMock(return_value=True)
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "user"

        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_ZONE: "zone.home",
                CONF_RADIUS_KM: 8.0,
                CONF_BUSHFIRE_RADIUS_KM: 30.0,
                CONF_BIN_DAY: "",
                CONF_RECYCLE_WEEK: "",
            },
        )
    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["title"] == "Ipswich City Council (Ipswich CBD)"
    assert result2["data"] == {
        CONF_ZONE: "zone.home",
        CONF_RADIUS_KM: 8.0,
        CONF_BUSHFIRE_RADIUS_KM: 30.0,
        CONF_BIN_DAY: "",
        CONF_RECYCLE_WEEK: "",
    }
    assert result2["options"][CONF_EMERGENCY_INTERVAL_MIN] == 10
    assert result2["options"][CONF_ENVIRONMENT_INTERVAL_MIN] == 30
    assert result2["options"][CONF_COMMUNITY_INTERVAL_HOURS] == 6


async def test_user_flow_creates_entry_with_manual_waste(hass: HomeAssistant) -> None:
    _set_zone(hass, "zone.home", "Home")
    with patch(
        "custom_components.ipswich.async_setup_entry", new=AsyncMock(return_value=True)
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_ZONE: "zone.home",
                CONF_RADIUS_KM: 5.0,
                CONF_BUSHFIRE_RADIUS_KM: 25.0,
                CONF_BIN_DAY: "TUESDAY",
                CONF_RECYCLE_WEEK: "WEEK 1",
            },
        )
    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["data"][CONF_BIN_DAY] == "TUESDAY"
    assert result2["data"][CONF_RECYCLE_WEEK] == "WEEK 1"


async def test_user_flow_invalid_zone_and_bin_day_required(hass: HomeAssistant) -> None:
    _set_zone(hass, "zone.home")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    bad_zone = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_ZONE: "zone.missing",
            CONF_RADIUS_KM: 5.0,
            CONF_BUSHFIRE_RADIUS_KM: 25.0,
        },
    )
    assert bad_zone["type"] is FlowResultType.FORM
    assert bad_zone["errors"] == {CONF_ZONE: "invalid_zone"}

    bad_waste = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_ZONE: "zone.home",
            CONF_RADIUS_KM: 5.0,
            CONF_BUSHFIRE_RADIUS_KM: 25.0,
            CONF_BIN_DAY: "",
            CONF_RECYCLE_WEEK: "WEEK 2",
        },
    )
    assert bad_waste["type"] is FlowResultType.FORM
    assert bad_waste["errors"] == {CONF_BIN_DAY: "bin_day_required"}


async def test_user_flow_aborts_on_duplicate_zone(hass: HomeAssistant) -> None:
    _set_zone(hass, "zone.home")
    MockConfigEntry(
        domain=DOMAIN,
        unique_id="zone.home",
        data={CONF_ZONE: "zone.home"},
    ).add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    aborted = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_ZONE: "zone.home",
            CONF_RADIUS_KM: 5.0,
            CONF_BUSHFIRE_RADIUS_KM: 25.0,
        },
    )
    assert aborted["type"] is FlowResultType.ABORT
    assert aborted["reason"] == "already_configured"


async def test_reconfigure_flow_updates_entry_and_clears_overridden_options(
    hass: HomeAssistant,
) -> None:
    _set_zone(hass, "zone.home", "Home")
    _set_zone(hass, "zone.work", "Work")
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="zone.home",
        data={CONF_ZONE: "zone.home", CONF_RADIUS_KM: 5.0},
        options={
            CONF_RADIUS_KM: 12.0,
            CONF_EMERGENCY_INTERVAL_MIN: 15,
        },
    )
    entry.add_to_hass(hass)

    with patch(
        "custom_components.ipswich.async_setup_entry", new=AsyncMock(return_value=True)
    ):
        result = await entry.start_reconfigure_flow(hass)
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "reconfigure"

        updated = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_ZONE: "zone.work",
                CONF_RADIUS_KM: 7.5,
                CONF_BUSHFIRE_RADIUS_KM: 40.0,
                CONF_BIN_DAY: "THURSDAY",
                CONF_RECYCLE_WEEK: "WEEK 2",
            },
        )
    assert updated["type"] is FlowResultType.ABORT
    assert updated["reason"] == "reconfigure_successful"
    assert entry.unique_id == "zone.work"
    assert entry.data[CONF_ZONE] == "zone.work"
    assert entry.data[CONF_RADIUS_KM] == 7.5
    assert entry.data[CONF_BIN_DAY] == "THURSDAY"
    assert CONF_RADIUS_KM not in entry.options
    assert entry.options[CONF_EMERGENCY_INTERVAL_MIN] == 15


async def test_reconfigure_aborts_when_target_zone_already_configured(
    hass: HomeAssistant,
) -> None:
    _set_zone(hass, "zone.home")
    _set_zone(hass, "zone.other")
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="zone.home",
        data={CONF_ZONE: "zone.home"},
    )
    entry.add_to_hass(hass)
    MockConfigEntry(
        domain=DOMAIN,
        unique_id="zone.other",
        data={CONF_ZONE: "zone.other"},
    ).add_to_hass(hass)

    result = await entry.start_reconfigure_flow(hass)
    aborted = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_ZONE: "zone.other",
            CONF_RADIUS_KM: 5.0,
            CONF_BUSHFIRE_RADIUS_KM: 25.0,
        },
    )
    assert aborted["type"] is FlowResultType.ABORT
    assert aborted["reason"] == "already_configured"


async def test_options_flow_updates_and_validates(hass: HomeAssistant) -> None:
    _set_zone(hass, "zone.home")
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="zone.home",
        data={CONF_ZONE: "zone.home"},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    invalid = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_ZONE: "zone.missing",
            CONF_RADIUS_KM: 5.0,
            CONF_BUSHFIRE_RADIUS_KM: 25.0,
            CONF_BIN_DAY: "",
            CONF_RECYCLE_WEEK: "",
            CONF_EMERGENCY_INTERVAL_MIN: 15,
            CONF_ENVIRONMENT_INTERVAL_MIN: 45,
            CONF_COMMUNITY_INTERVAL_HOURS: 8,
        },
    )
    assert invalid["errors"] == {CONF_ZONE: "invalid_zone"}

    bad_waste = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_ZONE: "zone.home",
            CONF_RADIUS_KM: 5.0,
            CONF_BUSHFIRE_RADIUS_KM: 25.0,
            CONF_BIN_DAY: "",
            CONF_RECYCLE_WEEK: "WEEK 1",
            CONF_EMERGENCY_INTERVAL_MIN: 15,
            CONF_ENVIRONMENT_INTERVAL_MIN: 45,
            CONF_COMMUNITY_INTERVAL_HOURS: 8,
        },
    )
    assert bad_waste["errors"] == {CONF_BIN_DAY: "bin_day_required"}

    with patch(
        "custom_components.ipswich.async_setup_entry", new=AsyncMock(return_value=True)
    ):
        saved = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {
                CONF_ZONE: "zone.home",
                CONF_RADIUS_KM: 10.0,
                CONF_BUSHFIRE_RADIUS_KM: 35.0,
                CONF_BIN_DAY: "WEDNESDAY",
                CONF_RECYCLE_WEEK: "WEEK 1",
                CONF_EMERGENCY_INTERVAL_MIN: 15,
                CONF_ENVIRONMENT_INTERVAL_MIN: 45,
                CONF_COMMUNITY_INTERVAL_HOURS: 8,
            },
        )
    assert saved["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_RADIUS_KM] == 10.0
    assert entry.options[CONF_BIN_DAY] == "WEDNESDAY"
    assert entry.options[CONF_EMERGENCY_INTERVAL_MIN] == 15
    assert entry.options[CONF_ENVIRONMENT_INTERVAL_MIN] == 45
    assert entry.options[CONF_COMMUNITY_INTERVAL_HOURS] == 8
