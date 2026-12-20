"""Binary sensor platform for the Ipswich City Council integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from . import IpswichConfigEntry
from .const import DEVICE_EMERGENCY, DEVICE_HOLIDAYS, DEVICE_WASTE, LOCAL_TIMEZONE
from .coordinator import CommunityCoordinator, EmergencyCoordinator
from .entity import IpswichEntity
from .models import CommunityData, EmergencyData, HolidayEvent
from .waste import (
    organics_out_tonight,
    put_bins_out_tonight,
    recycling_out_tonight,
)

_BRISBANE_TZ = ZoneInfo(LOCAL_TIMEZONE)

DEVICE_NAME_EMERGENCY = "Ipswich Emergency"
DEVICE_NAME_HOLIDAYS = "Ipswich Holidays"
DEVICE_NAME_WASTE = "Ipswich Waste"

_CLOSED_CENTRE_STATUSES = frozenset({"closed", "inactive", "unavailable", "standby"})


@dataclass(frozen=True, kw_only=True)
class IpswichBinarySensorDescription[DataT](BinarySensorEntityDescription):
    """Describe an Ipswich City Council binary sensor entity."""

    device_group: str
    device_name: str
    is_on_fn: Callable[[DataT], bool | None]
    attrs_fn: Callable[[DataT], dict[str, Any]] | None = None


def _today_local() -> date:
    """Return today's date in Ipswich local time (Australia/Brisbane)."""
    return datetime.now(tz=_BRISBANE_TZ).date()


def _has_flooded_road(data: EmergencyData) -> bool:
    """Return True if any nearby road incident mentions flooding."""
    for incident in data.road_incidents:
        combined = " ".join(
            part
            for part in (
                incident.title,
                incident.event_type,
                incident.reason,
                incident.description,
            )
            if part
        ).lower()
        if "flood" in combined:
            return True
    return False


def _active_public_holiday(
    events: tuple[HolidayEvent, ...], today: date
) -> HolidayEvent | None:
    """Return the active QLD public holiday on *today*, if any."""
    for event in events:
        if event.start_date == today or (event.start_date <= today < event.end_date):
            return event
    return None


def _active_school_holiday(
    events: tuple[HolidayEvent, ...], today: date
) -> HolidayEvent | None:
    """Return the active QLD school holiday covering *today*, if any."""
    for event in events:
        if event.start_date <= today < event.end_date:
            return event
    return None


def _next_holiday_after(
    events: tuple[HolidayEvent, ...], today: date
) -> HolidayEvent | None:
    """Return the earliest holiday event starting strictly after *today*."""
    upcoming = [event for event in events if event.start_date > today]
    if not upcoming:
        return None
    return min(upcoming, key=lambda event: event.start_date)


def _public_holiday_attrs(data: CommunityData) -> dict[str, Any]:
    """Return attributes for the QLD public holiday binary sensor."""
    today = _today_local()
    active = _active_public_holiday(data.public_holidays, today)
    nxt = _next_holiday_after(data.public_holidays, today)
    return {
        "holiday_name": active.name if active is not None else None,
        "next_holiday": nxt.name if nxt is not None else None,
        "next_holiday_date": nxt.start_date.isoformat() if nxt is not None else None,
    }


def _school_holiday_attrs(data: CommunityData) -> dict[str, Any]:
    """Return attributes for the QLD school holidays binary sensor."""
    today = _today_local()
    active = _active_school_holiday(data.school_holidays, today)
    nxt = _next_holiday_after(data.school_holidays, today)
    return {
        "period_name": active.name if active is not None else None,
        "end_date": active.end_date.isoformat() if active is not None else None,
        "next_period": nxt.name if nxt is not None else None,
        "next_period_start": nxt.start_date.isoformat() if nxt is not None else None,
    }


EMERGENCY_BINARY_SENSORS: tuple[IpswichBinarySensorDescription[EmergencyData], ...] = (
    IpswichBinarySensorDescription(
        key="bushfire_warning_nearby",
        translation_key="bushfire_warning_nearby",
        device_class=BinarySensorDeviceClass.SAFETY,
        icon="mdi:fire-alert",
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        is_on_fn=lambda data: bool(data.bushfire_warnings),
        attrs_fn=lambda data: {"count": len(data.bushfire_warnings)},
    ),
    IpswichBinarySensorDescription(
        key="road_incidents_nearby",
        translation_key="road_incidents_nearby",
        device_class=BinarySensorDeviceClass.PROBLEM,
        icon="mdi:road-variant",
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        is_on_fn=lambda data: bool(data.road_incidents),
        attrs_fn=lambda data: {"count": len(data.road_incidents)},
    ),
    IpswichBinarySensorDescription(
        key="flooded_roads_nearby",
        translation_key="flooded_roads_nearby",
        device_class=BinarySensorDeviceClass.SAFETY,
        icon="mdi:car-wash",
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        is_on_fn=_has_flooded_road,
    ),
    IpswichBinarySensorDescription(
        key="power_outage_active",
        translation_key="power_outage_active",
        device_class=BinarySensorDeviceClass.PROBLEM,
        icon="mdi:transmission-tower-off",
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        is_on_fn=lambda data: bool(data.power_outages or data.council_outages),
        attrs_fn=lambda data: {
            "energex_outages": len(data.power_outages),
            "customers_affected": sum(o.customers_affected for o in data.power_outages),
            "council_outages": len(data.council_outages),
        },
    ),
    IpswichBinarySensorDescription(
        key="evacuation_centres_open",
        translation_key="evacuation_centres_open",
        device_class=BinarySensorDeviceClass.SAFETY,
        icon="mdi:home-group",
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        is_on_fn=lambda data: any(
            (centre.status or "").strip().lower() not in _CLOSED_CENTRE_STATUSES
            for centre in data.evacuation_centres
        ),
    ),
    IpswichBinarySensorDescription(
        key="school_closures_active",
        translation_key="school_closures_active",
        device_class=BinarySensorDeviceClass.PROBLEM,
        icon="mdi:school",
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        is_on_fn=lambda data: bool(data.school_closures),
        attrs_fn=lambda data: {"count": len(data.school_closures)},
    ),
    IpswichBinarySensorDescription(
        key="weather_warning_active",
        translation_key="weather_warning_active",
        device_class=BinarySensorDeviceClass.SAFETY,
        icon="mdi:weather-lightning-rainy",
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        is_on_fn=lambda data: bool(data.weather_warnings),
        attrs_fn=lambda data: {"count": len(data.weather_warnings)},
    ),
    IpswichBinarySensorDescription(
        key="fire_ban_active",
        translation_key="fire_ban_active",
        device_class=BinarySensorDeviceClass.SAFETY,
        icon="mdi:fire-off",
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        is_on_fn=lambda data: (
            (data.fire_danger.toban or "").strip().lower() in ("yes", "true", "active")
            if data.fire_danger is not None and data.fire_danger.toban is not None
            else False
        ),
        attrs_fn=lambda data: (
            {
                "rating": data.fire_danger.rating,
                "toban": data.fire_danger.toban,
                "district_code": data.fire_danger.district_code,
            }
            if data.fire_danger is not None
            else {}
        ),
    ),
)

COMMUNITY_BINARY_SENSORS: tuple[IpswichBinarySensorDescription[CommunityData], ...] = (
    IpswichBinarySensorDescription(
        key="qld_public_holiday",
        translation_key="qld_public_holiday",
        icon="mdi:calendar-star",
        device_group=DEVICE_HOLIDAYS,
        device_name=DEVICE_NAME_HOLIDAYS,
        is_on_fn=lambda data: (
            _active_public_holiday(data.public_holidays, _today_local()) is not None
        ),
        attrs_fn=_public_holiday_attrs,
    ),
    IpswichBinarySensorDescription(
        key="qld_school_holidays",
        translation_key="qld_school_holidays",
        icon="mdi:school-outline",
        device_group=DEVICE_HOLIDAYS,
        device_name=DEVICE_NAME_HOLIDAYS,
        is_on_fn=lambda data: (
            _active_school_holiday(data.school_holidays, _today_local()) is not None
        ),
        attrs_fn=_school_holiday_attrs,
    ),
)


class IpswichBinarySensor[DataT](
    IpswichEntity[DataUpdateCoordinator[DataT]],
    BinarySensorEntity,
):
    """Coordinator-backed binary sensor entity."""

    entity_description: IpswichBinarySensorDescription[DataT]

    def __init__(
        self,
        coordinator: DataUpdateCoordinator[DataT],
        entry_id: str,
        description: IpswichBinarySensorDescription[DataT],
    ) -> None:
        """Initialise binary sensor from description."""
        super().__init__(
            coordinator=coordinator,
            entry_id=entry_id,
            group_key=description.device_group,
            device_name=description.device_name,
            unique_suffix=f"binary_{description.key}",
        )
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        """Return current binary sensor state."""
        data = self.coordinator.data
        if data is None:
            return None
        return self.entity_description.is_on_fn(data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return optional extra state attributes."""
        data = self.coordinator.data
        if data is None or self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(data)


class _IpswichWasteBinarySensor(
    IpswichEntity[CommunityCoordinator],
    BinarySensorEntity,
):
    """Bin-night reminder binary sensor enabled when ``bin_day`` is configured."""

    def __init__(
        self,
        coordinator: CommunityCoordinator,
        entry_id: str,
        key: str,
        *,
        icon: str,
    ) -> None:
        """Initialise waste reminder binary sensor."""
        super().__init__(
            coordinator=coordinator,
            entry_id=entry_id,
            group_key=DEVICE_WASTE,
            device_name=DEVICE_NAME_WASTE,
            unique_suffix=f"binary_{key}",
        )
        self._key = key
        self._attr_translation_key = key
        self._attr_icon = icon

    @property
    def is_on(self) -> bool:
        """Return True when the bin goes out tonight in Brisbane local time."""
        today = _today_local()
        bin_day = self.coordinator.bin_day
        recycle_week = self.coordinator.recycle_week
        if self._key == "put_bins_out_tonight":
            return put_bins_out_tonight(bin_day, today)
        if self._key == "recycling_out_tonight":
            return recycling_out_tonight(bin_day, recycle_week, today)
        if self._key == "organics_out_tonight":
            return organics_out_tonight(bin_day, recycle_week, today)
        return False

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return waste schedule attributes."""
        return {
            "bin_day": self.coordinator.bin_day,
            "recycle_week": self.coordinator.recycle_week,
            "source": "manual_schedule",
        }


async def async_setup_entry(
    hass: HomeAssistant,
    entry: IpswichConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Ipswich City Council binary sensor entities."""
    runtime = entry.runtime_data
    emergency: EmergencyCoordinator = runtime.emergency
    community: CommunityCoordinator = runtime.community

    entities: list[BinarySensorEntity] = [
        *(
            IpswichBinarySensor(emergency, entry.entry_id, desc)
            for desc in EMERGENCY_BINARY_SENSORS
        ),
        *(
            IpswichBinarySensor(community, entry.entry_id, desc)
            for desc in COMMUNITY_BINARY_SENSORS
        ),
    ]

    if community.bin_day:
        entities.append(
            _IpswichWasteBinarySensor(
                community,
                entry.entry_id,
                "put_bins_out_tonight",
                icon="mdi:trash-can-outline",
            )
        )
        if community.recycle_week:
            entities.extend(
                [
                    _IpswichWasteBinarySensor(
                        community,
                        entry.entry_id,
                        "recycling_out_tonight",
                        icon="mdi:recycle",
                    ),
                    _IpswichWasteBinarySensor(
                        community,
                        entry.entry_id,
                        "organics_out_tonight",
                        icon="mdi:leaf",
                    ),
                ]
            )

    async_add_entities(entities)
