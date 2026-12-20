"""Tiered DataUpdateCoordinators for Ipswich City Council."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import IpswichClient
from .const import (
    CONF_BIN_DAY,
    CONF_BUSHFIRE_RADIUS_KM,
    CONF_COMMUNITY_INTERVAL_HOURS,
    CONF_EMERGENCY_INTERVAL_MIN,
    CONF_ENVIRONMENT_INTERVAL_MIN,
    CONF_RADIUS_KM,
    CONF_RECYCLE_WEEK,
    CONF_ZONE,
    DEFAULT_BUSHFIRE_RADIUS_KM,
    DEFAULT_COMMUNITY_INTERVAL,
    DEFAULT_DAM_REFRESH_INTERVAL,
    DEFAULT_EMERGENCY_INTERVAL,
    DEFAULT_ENVIRONMENT_INTERVAL,
    DEFAULT_RADIUS_KM,
    DEFAULT_ZONE,
    DOMAIN,
)
from .models import CommunityData, EmergencyData, EnvironmentData
from .waste import normalise_recycle_week, normalise_weekday

_LOGGER = logging.getLogger(__name__)


def get_entry_option(entry: ConfigEntry, key: str, default: Any = None) -> Any:
    """Return a config setting where options always override data."""
    if key in entry.options and entry.options[key] is not None:
        return entry.options[key]
    if key in entry.data and entry.data[key] is not None:
        return entry.data[key]
    return default


def resolve_coordinates(hass: HomeAssistant, entry: ConfigEntry) -> tuple[float, float]:
    """Resolve ``(latitude, longitude)`` from the configured zone or HA home config."""
    zone_entity = str(get_entry_option(entry, CONF_ZONE, DEFAULT_ZONE) or DEFAULT_ZONE)
    zone_state = hass.states.get(zone_entity)
    if zone_state is not None:
        raw_lat = zone_state.attributes.get("latitude")
        raw_lon = zone_state.attributes.get("longitude")
        if raw_lat is not None and raw_lon is not None:
            try:
                return (float(raw_lat), float(raw_lon))
            except (TypeError, ValueError):
                _LOGGER.debug(
                    "Invalid coordinates on %s; falling back to HA home coordinates",
                    zone_entity,
                )
    return (float(hass.config.latitude), float(hass.config.longitude))


def _float_option(entry: ConfigEntry, key: str, default: float) -> float:
    """Parse a positive float setting from options or data."""
    raw = get_entry_option(entry, key, default)
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


def configured_bin_day(entry: ConfigEntry) -> str | None:
    """Return the optional normalised manual bin day from options or data."""
    raw = get_entry_option(entry, CONF_BIN_DAY, "")
    return normalise_weekday(str(raw) if raw is not None else "")


def configured_recycle_week(entry: ConfigEntry) -> str | None:
    """Return the optional normalised manual recycle week from options or data."""
    raw = get_entry_option(entry, CONF_RECYCLE_WEEK, "")
    return normalise_recycle_week(str(raw) if raw is not None else "")


class EmergencyCoordinator(DataUpdateCoordinator[EmergencyData]):
    """Fast-cadence coordinator for roads, fires, outages, centres, and warnings."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: IpswichClient,
    ) -> None:
        """Initialise the emergency coordinator."""
        interval_min = _float_option(
            entry,
            CONF_EMERGENCY_INTERVAL_MIN,
            DEFAULT_EMERGENCY_INTERVAL.total_seconds() / 60.0,
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_emergency",
            update_interval=timedelta(minutes=interval_min),
        )
        self.client = client

    @property
    def radius_km(self) -> float:
        """Return configured local proximity radius in kilometres."""
        return _float_option(self.config_entry, CONF_RADIUS_KM, DEFAULT_RADIUS_KM)

    @property
    def bushfire_radius_km(self) -> float:
        """Return configured bushfire warning radius in kilometres."""
        return _float_option(
            self.config_entry, CONF_BUSHFIRE_RADIUS_KM, DEFAULT_BUSHFIRE_RADIUS_KM
        )

    async def _async_update_data(self) -> EmergencyData:
        """Fetch emergency sources with per-source partial-failure resilience."""
        lat, lon = resolve_coordinates(self.hass, self.config_entry)
        prev = self.data or EmergencyData()
        radius = self.radius_km
        fire_radius = self.bushfire_radius_km

        batch_a, batch_b = await asyncio.gather(
            asyncio.gather(
                self.client.fetch_bushfire_warnings(lat, lon, fire_radius),
                self.client.fetch_road_incidents(lat, lon, radius),
                self.client.fetch_evacuation_centres(lat, lon),
                self.client.fetch_council_outages(lat, lon, radius),
                self.client.fetch_power_outages(),
                return_exceptions=True,
            ),
            asyncio.gather(
                self.client.fetch_bulletins(),
                self.client.fetch_operations(),
                self.client.fetch_school_closures(),
                self.client.fetch_fire_danger_rating(),
                self.client.fetch_weather_warnings(),
                return_exceptions=True,
            ),
        )
        fire_res, road_res, evac_res, c_out_res, p_out_res = batch_a
        bull_res, ops_res, school_res, fdr_res, warn_res = batch_b

        all_results: tuple[tuple[str, Any], ...] = (
            ("bushfire_warnings", fire_res),
            ("road_incidents", road_res),
            ("evacuation_centres", evac_res),
            ("council_outages", c_out_res),
            ("power_outages", p_out_res),
            ("bulletins", bull_res),
            ("operations", ops_res),
            ("school_closures", school_res),
            ("fire_danger", fdr_res),
            ("weather_warnings", warn_res),
        )
        failures = 0
        for label, res in all_results:
            if isinstance(res, BaseException):
                failures += 1
                _LOGGER.warning("Ipswich emergency source %s failed: %s", label, res)

        if failures == len(all_results):
            raise UpdateFailed("All Ipswich emergency data sources failed")

        return EmergencyData(
            bushfire_warnings=(
                prev.bushfire_warnings
                if isinstance(fire_res, BaseException)
                else tuple(fire_res)
            ),
            road_incidents=(
                prev.road_incidents
                if isinstance(road_res, BaseException)
                else tuple(road_res)
            ),
            evacuation_centres=(
                prev.evacuation_centres
                if isinstance(evac_res, BaseException)
                else tuple(evac_res)
            ),
            council_outages=(
                prev.council_outages
                if isinstance(c_out_res, BaseException)
                else tuple(c_out_res)
            ),
            power_outages=(
                prev.power_outages
                if isinstance(p_out_res, BaseException)
                else tuple(p_out_res)
            ),
            bulletins=(
                prev.bulletins
                if isinstance(bull_res, BaseException)
                else tuple(bull_res)
            ),
            operations=(
                prev.operations
                if isinstance(ops_res, BaseException)
                else tuple(ops_res)
            ),
            school_closures=(
                prev.school_closures
                if isinstance(school_res, BaseException)
                else tuple(school_res)
            ),
            fire_danger=(
                prev.fire_danger if isinstance(fdr_res, BaseException) else fdr_res
            ),
            weather_warnings=(
                prev.weather_warnings
                if isinstance(warn_res, BaseException)
                else tuple(warn_res)
            ),
        )


class EnvironmentCoordinator(DataUpdateCoordinator[EnvironmentData]):
    """Medium-cadence coordinator for BoM weather, air quality, and Seqwater dams."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: IpswichClient,
    ) -> None:
        """Initialise the weather, air quality, and dam-levels coordinator."""
        interval_min = _float_option(
            entry,
            CONF_ENVIRONMENT_INTERVAL_MIN,
            DEFAULT_ENVIRONMENT_INTERVAL.total_seconds() / 60.0,
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_environment",
            update_interval=timedelta(minutes=interval_min),
        )
        self.client = client
        self._last_dams_fetch: datetime | None = None

    def _should_refresh_dams(self, prev: EnvironmentData) -> bool:
        """Return True when Seqwater dam levels are due for refresh (every 6 h)."""
        if self._last_dams_fetch is None or not prev.dams:
            return True
        return (datetime.now(tz=UTC) - self._last_dams_fetch) >= (
            DEFAULT_DAM_REFRESH_INTERVAL
        )

    async def _async_update_data(self) -> EnvironmentData:
        """Fetch BoM observations, air quality, and throttled Seqwater dam levels."""
        lat, lon = resolve_coordinates(self.hass, self.config_entry)
        prev = self.data or EnvironmentData()
        refresh_dams = self._should_refresh_dams(prev)

        coros: list[Any] = [
            self.client.fetch_weather_observation(),
            self.client.fetch_air_quality(lat, lon),
        ]
        labels = ["weather", "air_quality"]
        if refresh_dams:
            coros.append(self.client.fetch_dam_levels())
            labels.append("dams")

        results = await asyncio.gather(*coros, return_exceptions=True)
        failures = 0
        for label, res in zip(labels, results, strict=True):
            if isinstance(res, BaseException):
                failures += 1
                _LOGGER.warning("Ipswich environment source %s failed: %s", label, res)

        if failures == len(results):
            raise UpdateFailed("All Ipswich environment data sources failed")

        weather_res = results[0]
        aq_res = results[1]
        dams = prev.dams
        if refresh_dams:
            dam_res = results[2]
            if not isinstance(dam_res, BaseException):
                dams = dam_res
                self._last_dams_fetch = datetime.now(tz=UTC)

        return EnvironmentData(
            weather=(
                prev.weather if isinstance(weather_res, BaseException) else weather_res
            ),
            air_quality=(
                prev.air_quality if isinstance(aq_res, BaseException) else aq_res
            ),
            dams=dams,
        )


class CommunityCoordinator(DataUpdateCoordinator[CommunityData]):
    """Slow-cadence coordinator for capital projects, libraries, and QLD holidays."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: IpswichClient,
    ) -> None:
        """Initialise the community coordinator."""
        interval_hours = _float_option(
            entry,
            CONF_COMMUNITY_INTERVAL_HOURS,
            DEFAULT_COMMUNITY_INTERVAL.total_seconds() / 3600.0,
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_community",
            update_interval=timedelta(hours=interval_hours),
        )
        self.client = client

    @property
    def radius_km(self) -> float:
        """Return configured local proximity radius in kilometres."""
        return _float_option(self.config_entry, CONF_RADIUS_KM, DEFAULT_RADIUS_KM)

    @property
    def bin_day(self) -> str | None:
        """Return the optional configured manual bin collection weekday."""
        return configured_bin_day(self.config_entry)

    @property
    def recycle_week(self) -> str | None:
        """Return optional manual recycle fortnight ('WEEK 1' or 'WEEK 2')."""
        return configured_recycle_week(self.config_entry)

    async def _async_update_data(self) -> CommunityData:
        """Fetch capital projects, libraries, and Queensland holidays."""
        lat, lon = resolve_coordinates(self.hass, self.config_entry)
        prev = self.data or CommunityData()

        results = await asyncio.gather(
            self.client.fetch_capital_projects(lat, lon, self.radius_km),
            self.client.fetch_libraries(lat, lon),
            self.client.fetch_public_holidays(),
            self.client.fetch_school_holidays(),
            return_exceptions=True,
        )
        proj_res, lib_res, pub_res, sch_res = results

        all_results: tuple[tuple[str, Any], ...] = (
            ("capital_projects", proj_res),
            ("libraries", lib_res),
            ("public_holidays", pub_res),
            ("school_holidays", sch_res),
        )
        failures = 0
        for label, res in all_results:
            if isinstance(res, BaseException):
                failures += 1
                _LOGGER.warning("Ipswich community source %s failed: %s", label, res)

        if failures == len(all_results):
            raise UpdateFailed("All Ipswich community data sources failed")

        nearest_branch = prev.nearest_branch_library
        nearest_mobile = prev.nearest_mobile_library
        if not isinstance(lib_res, BaseException):
            nearest_branch, nearest_mobile = lib_res

        return CommunityData(
            capital_projects=(
                prev.capital_projects
                if isinstance(proj_res, BaseException)
                else tuple(proj_res)
            ),
            nearest_branch_library=nearest_branch,
            nearest_mobile_library=nearest_mobile,
            public_holidays=(
                prev.public_holidays
                if isinstance(pub_res, BaseException)
                else tuple(pub_res)
            ),
            school_holidays=(
                prev.school_holidays
                if isinstance(sch_res, BaseException)
                else tuple(sch_res)
            ),
        )
