"""The Ipswich City Council integration."""

from __future__ import annotations

import asyncio

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .client import IpswichClient
from .coordinator import (
    CommunityCoordinator,
    EmergencyCoordinator,
    EnvironmentCoordinator,
)
from .models import IpswichRuntimeData

type IpswichConfigEntry = ConfigEntry[IpswichRuntimeData]

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.CALENDAR,
    Platform.GEO_LOCATION,
]


async def async_setup_entry(hass: HomeAssistant, entry: IpswichConfigEntry) -> bool:
    """Set up Ipswich City Council from a config entry."""
    session = async_get_clientsession(hass)
    client = IpswichClient(session)

    emergency = EmergencyCoordinator(hass, entry, client)
    environment = EnvironmentCoordinator(hass, entry, client)
    community = CommunityCoordinator(hass, entry, client)

    await asyncio.gather(
        emergency.async_config_entry_first_refresh(),
        environment.async_config_entry_first_refresh(),
        community.async_config_entry_first_refresh(),
    )

    entry.runtime_data = IpswichRuntimeData(
        client=client,
        emergency=emergency,
        environment=environment,
        community=community,
    )

    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: IpswichConfigEntry) -> bool:
    """Unload an Ipswich City Council config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload_entry(hass: HomeAssistant, entry: IpswichConfigEntry) -> None:
    """Reload the config entry when options are updated."""
    await hass.config_entries.async_reload(entry.entry_id)
