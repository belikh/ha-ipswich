"""Config flow, reconfigure flow, and options flow for Ipswich City Council."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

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
    DEFAULT_EMERGENCY_INTERVAL,
    DEFAULT_ENVIRONMENT_INTERVAL,
    DEFAULT_RADIUS_KM,
    DEFAULT_ZONE,
    DOMAIN,
    MAX_BUSHFIRE_RADIUS_KM,
    MAX_COMMUNITY_INTERVAL_HOURS,
    MAX_EMERGENCY_INTERVAL_MIN,
    MAX_ENVIRONMENT_INTERVAL_MIN,
    MAX_RADIUS_KM,
    MIN_BUSHFIRE_RADIUS_KM,
    MIN_COMMUNITY_INTERVAL_HOURS,
    MIN_EMERGENCY_INTERVAL_MIN,
    MIN_ENVIRONMENT_INTERVAL_MIN,
    MIN_RADIUS_KM,
    RECYCLE_WEEK_OPTIONS,
    WEEKDAY_OPTIONS,
)
from .coordinator import get_entry_option
from .waste import normalise_recycle_week, normalise_weekday

_RECONFIGURE_KEYS = frozenset(
    {
        CONF_ZONE,
        CONF_RADIUS_KM,
        CONF_BUSHFIRE_RADIUS_KM,
        CONF_BIN_DAY,
        CONF_RECYCLE_WEEK,
    }
)


def _zone_coordinates(
    hass: HomeAssistant, zone_entity_id: str
) -> tuple[float, float] | None:
    """Return ``(latitude, longitude)`` for *zone_entity_id*, or ``None`` if invalid."""
    state = hass.states.get(zone_entity_id)
    if state is None:
        return None
    raw_lat = state.attributes.get("latitude")
    raw_lon = state.attributes.get("longitude")
    if raw_lat is None or raw_lon is None:
        return None
    try:
        return (float(raw_lat), float(raw_lon))
    except (TypeError, ValueError):
        return None


def _build_unique_id(zone: str) -> str:
    """Build a normalised lowercase unique ID scoped to *zone*."""
    return zone.strip().lower()


def _entry_title(hass: HomeAssistant, zone: str) -> str:
    """Build a human-friendly config entry title for *zone*."""
    state = hass.states.get(zone)
    label = (
        str(state.attributes.get("friendly_name") or zone)
        if state is not None
        else zone
    )
    return f"Ipswich City Council ({label})"


def _bin_day_selector() -> SelectSelector:
    """Build an optional weekday selector for manual bin schedules."""
    options = [SelectOptionDict(value="", label="Not configured")]
    options.extend(
        SelectOptionDict(value=day, label=day.title()) for day in WEEKDAY_OPTIONS
    )
    return SelectSelector(
        SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN)
    )


def _recycle_week_selector() -> SelectSelector:
    """Build an optional fortnightly recycle-week selector."""
    options = [SelectOptionDict(value="", label="Not configured")]
    options.extend(
        SelectOptionDict(value=wk, label=wk.title()) for wk in RECYCLE_WEEK_OPTIONS
    )
    return SelectSelector(
        SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN)
    )


def _location_schema(
    *,
    zone: str = DEFAULT_ZONE,
    radius_km: float = DEFAULT_RADIUS_KM,
    bushfire_radius_km: float = DEFAULT_BUSHFIRE_RADIUS_KM,
    bin_day: str = "",
    recycle_week: str = "",
) -> vol.Schema:
    """Build the setup / reconfigure schema."""
    return vol.Schema(
        {
            vol.Required(CONF_ZONE, default=zone): EntitySelector(
                EntitySelectorConfig(domain="zone", multiple=False)
            ),
            vol.Required(CONF_RADIUS_KM, default=radius_km): NumberSelector(
                NumberSelectorConfig(
                    min=MIN_RADIUS_KM,
                    max=MAX_RADIUS_KM,
                    step=0.5,
                    unit_of_measurement="km",
                    mode=NumberSelectorMode.BOX,
                )
            ),
            vol.Required(
                CONF_BUSHFIRE_RADIUS_KM, default=bushfire_radius_km
            ): NumberSelector(
                NumberSelectorConfig(
                    min=MIN_BUSHFIRE_RADIUS_KM,
                    max=MAX_BUSHFIRE_RADIUS_KM,
                    step=1.0,
                    unit_of_measurement="km",
                    mode=NumberSelectorMode.BOX,
                )
            ),
            vol.Optional(CONF_BIN_DAY, default=bin_day): _bin_day_selector(),
            vol.Optional(
                CONF_RECYCLE_WEEK, default=recycle_week
            ): _recycle_week_selector(),
        }
    )


def _options_schema(entry: ConfigEntry) -> vol.Schema:
    """Build the options flow schema with polling intervals and location overrides."""
    zone = str(get_entry_option(entry, CONF_ZONE, DEFAULT_ZONE) or DEFAULT_ZONE)
    radius_km = float(get_entry_option(entry, CONF_RADIUS_KM, DEFAULT_RADIUS_KM))
    bushfire_radius_km = float(
        get_entry_option(entry, CONF_BUSHFIRE_RADIUS_KM, DEFAULT_BUSHFIRE_RADIUS_KM)
    )
    bin_day = str(get_entry_option(entry, CONF_BIN_DAY, "") or "")
    recycle_week = str(get_entry_option(entry, CONF_RECYCLE_WEEK, "") or "")
    emergency_min = int(
        float(
            get_entry_option(
                entry,
                CONF_EMERGENCY_INTERVAL_MIN,
                DEFAULT_EMERGENCY_INTERVAL.total_seconds() / 60.0,
            )
        )
    )
    environment_min = int(
        float(
            get_entry_option(
                entry,
                CONF_ENVIRONMENT_INTERVAL_MIN,
                DEFAULT_ENVIRONMENT_INTERVAL.total_seconds() / 60.0,
            )
        )
    )
    community_hours = int(
        float(
            get_entry_option(
                entry,
                CONF_COMMUNITY_INTERVAL_HOURS,
                DEFAULT_COMMUNITY_INTERVAL.total_seconds() / 3600.0,
            )
        )
    )
    return vol.Schema(
        {
            vol.Required(CONF_ZONE, default=zone): EntitySelector(
                EntitySelectorConfig(domain="zone", multiple=False)
            ),
            vol.Required(CONF_RADIUS_KM, default=radius_km): NumberSelector(
                NumberSelectorConfig(
                    min=MIN_RADIUS_KM,
                    max=MAX_RADIUS_KM,
                    step=0.5,
                    unit_of_measurement="km",
                    mode=NumberSelectorMode.BOX,
                )
            ),
            vol.Required(
                CONF_BUSHFIRE_RADIUS_KM, default=bushfire_radius_km
            ): NumberSelector(
                NumberSelectorConfig(
                    min=MIN_BUSHFIRE_RADIUS_KM,
                    max=MAX_BUSHFIRE_RADIUS_KM,
                    step=1.0,
                    unit_of_measurement="km",
                    mode=NumberSelectorMode.BOX,
                )
            ),
            vol.Optional(CONF_BIN_DAY, default=bin_day): _bin_day_selector(),
            vol.Optional(
                CONF_RECYCLE_WEEK, default=recycle_week
            ): _recycle_week_selector(),
            vol.Required(
                CONF_EMERGENCY_INTERVAL_MIN, default=emergency_min
            ): NumberSelector(
                NumberSelectorConfig(
                    min=MIN_EMERGENCY_INTERVAL_MIN,
                    max=MAX_EMERGENCY_INTERVAL_MIN,
                    step=1.0,
                    unit_of_measurement="min",
                    mode=NumberSelectorMode.BOX,
                )
            ),
            vol.Required(
                CONF_ENVIRONMENT_INTERVAL_MIN, default=environment_min
            ): NumberSelector(
                NumberSelectorConfig(
                    min=MIN_ENVIRONMENT_INTERVAL_MIN,
                    max=MAX_ENVIRONMENT_INTERVAL_MIN,
                    step=5.0,
                    unit_of_measurement="min",
                    mode=NumberSelectorMode.BOX,
                )
            ),
            vol.Required(
                CONF_COMMUNITY_INTERVAL_HOURS, default=community_hours
            ): NumberSelector(
                NumberSelectorConfig(
                    min=MIN_COMMUNITY_INTERVAL_HOURS,
                    max=MAX_COMMUNITY_INTERVAL_HOURS,
                    step=1.0,
                    unit_of_measurement="hours",
                    mode=NumberSelectorMode.BOX,
                )
            ),
        }
    )


def _normalise_location_input(user_input: dict[str, Any]) -> dict[str, Any]:
    """Normalise validated location and optional waste schedule inputs."""
    raw_bin_day = str(user_input.get(CONF_BIN_DAY) or "")
    raw_recycle = str(user_input.get(CONF_RECYCLE_WEEK) or "")
    bin_day = normalise_weekday(raw_bin_day) or ""
    recycle_week = normalise_recycle_week(raw_recycle) or ""
    return {
        CONF_ZONE: str(user_input.get(CONF_ZONE) or DEFAULT_ZONE),
        CONF_RADIUS_KM: float(user_input.get(CONF_RADIUS_KM, DEFAULT_RADIUS_KM)),
        CONF_BUSHFIRE_RADIUS_KM: float(
            user_input.get(CONF_BUSHFIRE_RADIUS_KM, DEFAULT_BUSHFIRE_RADIUS_KM)
        ),
        CONF_BIN_DAY: bin_day,
        CONF_RECYCLE_WEEK: recycle_week if bin_day else "",
    }


class IpswichConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle config and reconfigure flows for Ipswich City Council."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial configuration step."""
        errors: dict[str, str] = {}
        if user_input is not None:
            raw_recycle = normalise_recycle_week(
                str(user_input.get(CONF_RECYCLE_WEEK) or "")
            )
            cleaned = _normalise_location_input(user_input)
            zone = cleaned[CONF_ZONE]
            if _zone_coordinates(self.hass, zone) is None:
                errors[CONF_ZONE] = "invalid_zone"
            elif raw_recycle and not cleaned[CONF_BIN_DAY]:
                errors[CONF_BIN_DAY] = "bin_day_required"
            else:
                await self.async_set_unique_id(_build_unique_id(zone))
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=_entry_title(self.hass, zone),
                    data=cleaned,
                    options={
                        CONF_EMERGENCY_INTERVAL_MIN: int(
                            DEFAULT_EMERGENCY_INTERVAL.total_seconds() / 60.0
                        ),
                        CONF_ENVIRONMENT_INTERVAL_MIN: int(
                            DEFAULT_ENVIRONMENT_INTERVAL.total_seconds() / 60.0
                        ),
                        CONF_COMMUNITY_INTERVAL_HOURS: int(
                            DEFAULT_COMMUNITY_INTERVAL.total_seconds() / 3600.0
                        ),
                    },
                )

        defaults = (
            _normalise_location_input(user_input) if user_input is not None else {}
        )
        return self.async_show_form(
            step_id="user",
            data_schema=_location_schema(
                zone=defaults.get(CONF_ZONE, DEFAULT_ZONE),
                radius_km=defaults.get(CONF_RADIUS_KM, DEFAULT_RADIUS_KM),
                bushfire_radius_km=defaults.get(
                    CONF_BUSHFIRE_RADIUS_KM, DEFAULT_BUSHFIRE_RADIUS_KM
                ),
                bin_day=defaults.get(CONF_BIN_DAY, ""),
                recycle_week=defaults.get(CONF_RECYCLE_WEEK, ""),
            ),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle reconfiguration of zone, radii, and manual waste schedule."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            raw_recycle = normalise_recycle_week(
                str(user_input.get(CONF_RECYCLE_WEEK) or "")
            )
            cleaned = _normalise_location_input(user_input)
            zone = cleaned[CONF_ZONE]
            if _zone_coordinates(self.hass, zone) is None:
                errors[CONF_ZONE] = "invalid_zone"
            elif raw_recycle and not cleaned[CONF_BIN_DAY]:
                errors[CONF_BIN_DAY] = "bin_day_required"
            else:
                new_unique_id = _build_unique_id(zone)
                await self.async_set_unique_id(new_unique_id)
                if entry.unique_id != new_unique_id:
                    self._abort_if_unique_id_configured()
                new_data = {**entry.data, **cleaned}
                new_options = {
                    k: v for k, v in entry.options.items() if k not in _RECONFIGURE_KEYS
                }
                return self.async_update_reload_and_abort(
                    entry,
                    unique_id=new_unique_id,
                    title=_entry_title(self.hass, zone),
                    data=new_data,
                    options=new_options,
                )

        current_zone = str(get_entry_option(entry, CONF_ZONE, DEFAULT_ZONE))
        current_radius = float(
            get_entry_option(entry, CONF_RADIUS_KM, DEFAULT_RADIUS_KM)
        )
        current_fire = float(
            get_entry_option(entry, CONF_BUSHFIRE_RADIUS_KM, DEFAULT_BUSHFIRE_RADIUS_KM)
        )
        current_bin = str(get_entry_option(entry, CONF_BIN_DAY, "") or "")
        current_recycle = str(get_entry_option(entry, CONF_RECYCLE_WEEK, "") or "")
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_location_schema(
                zone=current_zone,
                radius_km=current_radius,
                bushfire_radius_km=current_fire,
                bin_day=current_bin,
                recycle_week=current_recycle,
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow handler."""
        return IpswichOptionsFlow()


class IpswichOptionsFlow(OptionsFlow):
    """Handle options updates for Ipswich City Council."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage location, waste schedule, and polling interval options."""
        errors: dict[str, str] = {}
        if user_input is not None:
            raw_recycle = normalise_recycle_week(
                str(user_input.get(CONF_RECYCLE_WEEK) or "")
            )
            cleaned = _normalise_location_input(user_input)
            zone = cleaned[CONF_ZONE]
            if _zone_coordinates(self.hass, zone) is None:
                errors[CONF_ZONE] = "invalid_zone"
            elif raw_recycle and not cleaned[CONF_BIN_DAY]:
                errors[CONF_BIN_DAY] = "bin_day_required"
            else:
                options = {
                    **self.config_entry.options,
                    **cleaned,
                    CONF_EMERGENCY_INTERVAL_MIN: int(
                        float(user_input[CONF_EMERGENCY_INTERVAL_MIN])
                    ),
                    CONF_ENVIRONMENT_INTERVAL_MIN: int(
                        float(user_input[CONF_ENVIRONMENT_INTERVAL_MIN])
                    ),
                    CONF_COMMUNITY_INTERVAL_HOURS: int(
                        float(user_input[CONF_COMMUNITY_INTERVAL_HOURS])
                    ),
                }
                return self.async_create_entry(title="", data=options)

        return self.async_show_form(
            step_id="init",
            data_schema=_options_schema(self.config_entry),
            errors=errors,
        )
