"""Sensor platform for the Ipswich City Council integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    CONCENTRATION_MICROGRAMS_PER_CUBIC_METER,
    PERCENTAGE,
    EntityCategory,
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from . import IpswichConfigEntry
from .const import (
    DEVICE_COMMUNITY,
    DEVICE_EMERGENCY,
    DEVICE_ENVIRONMENT,
    DEVICE_WASTE,
    DEVICE_WATER,
    LOCAL_TIMEZONE,
)
from .coordinator import (
    CommunityCoordinator,
    EmergencyCoordinator,
    EnvironmentCoordinator,
)
from .entity import IpswichEntity
from .models import (
    BushfireWarning,
    CommunityData,
    DamLevel,
    EmergencyData,
    EnvironmentData,
    EvacuationCentre,
)
from .waste import (
    collection_type,
    next_collection_date,
    next_organics_date,
    next_recycle_date,
    this_week_bins,
)

_BRISBANE_TZ = ZoneInfo(LOCAL_TIMEZONE)

DEVICE_NAME_EMERGENCY = "Ipswich Emergency"
DEVICE_NAME_ENVIRONMENT = "Ipswich Weather & Air"
DEVICE_NAME_WATER = "Ipswich Water"
DEVICE_NAME_COMMUNITY = "Ipswich Community"
DEVICE_NAME_WASTE = "Ipswich Waste"

_CLOSED_CENTRE_STATUSES = frozenset({"closed", "inactive", "unavailable", "standby"})
_INACTIVE_PROJECT_PHASES = frozenset({"historic", "completed"})


@dataclass(frozen=True, kw_only=True)
class IpswichSensorDescription[DataT](SensorEntityDescription):
    """Describe an Ipswich City Council sensor entity."""

    device_group: str
    device_name: str
    value_fn: Callable[[DataT], StateType | date | datetime]
    attrs_fn: Callable[[DataT], dict[str, Any]] | None = None


def _today_local() -> date:
    """Return today's date in Ipswich local time (Australia/Brisbane)."""
    return datetime.now(tz=_BRISBANE_TZ).date()


def _bushfire_severity_rank(level: str) -> int:
    """Rank QFD bushfire warning levels from lowest to highest severity."""
    lowered = level.lower()
    if "emergency" in lowered:
        return 3
    if "watch" in lowered:
        return 2
    if "advice" in lowered:
        return 1
    return 0


def _highest_bushfire_level(warnings: tuple[BushfireWarning, ...]) -> str | None:
    """Return the highest-severity warning level among active bushfire warnings."""
    if not warnings:
        return None
    return max(warnings, key=lambda item: _bushfire_severity_rank(item.level)).level


def _is_centre_open(centre: EvacuationCentre) -> bool:
    """Return True if an evacuation centre reports an open/active status."""
    status = (centre.status or "").strip().lower()
    if not status:
        return True
    return status not in _CLOSED_CENTRE_STATUSES


def _dam_value(data: EnvironmentData, key: str) -> float | None:
    """Return percentage level for Seqwater dam *key*."""
    dam = data.dams.get(key)
    return dam.percentage if dam is not None else None


def _dam_attrs(data: EnvironmentData, key: str) -> dict[str, Any]:
    """Return metadata attributes for Seqwater dam *key*."""
    dam: DamLevel | None = data.dams.get(key)
    if dam is None:
        return {}
    return {
        "dam_name": dam.name,
        "volume_ml": dam.volume_ml,
        "capacity_ml": dam.capacity_ml,
        "last_updated": dam.last_updated,
        "source_id": dam.source_id,
    }


def _dam_description(
    key: str,
    translation_key: str,
) -> IpswichSensorDescription[EnvironmentData]:
    """Build a Seqwater dam sensor description."""

    def _value(data: EnvironmentData) -> float | None:
        return _dam_value(data, key)

    def _attrs(data: EnvironmentData) -> dict[str, Any]:
        return _dam_attrs(data, key)

    return IpswichSensorDescription(
        key=translation_key,
        translation_key=translation_key,
        icon="mdi:water",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_WATER,
        device_name=DEVICE_NAME_WATER,
        value_fn=_value,
        attrs_fn=_attrs,
    )


def _ldcc_level(data: EmergencyData) -> str:
    """Return current LDCC activation level from operations feed."""
    if not data.operations:
        return "No active operations"
    first = data.operations[0]
    return first.level or first.status or first.name


def _capital_projects_attrs(data: CommunityData) -> dict[str, Any]:
    """Return phase breakdown and closest project summaries."""
    phases = {
        "under_construction": 0,
        "current_program": 0,
        "planned": 0,
        "on_hold": 0,
        "completed": 0,
        "historic": 0,
    }
    for proj in data.capital_projects:
        phase = (proj.phase or "").strip().lower()
        if "under construction" in phase:
            phases["under_construction"] += 1
        elif "current program" in phase:
            phases["current_program"] += 1
        elif "planned" in phase:
            phases["planned"] += 1
        elif "on hold" in phase:
            phases["on_hold"] += 1
        elif "completed" in phase:
            phases["completed"] += 1
        elif "historic" in phase:
            phases["historic"] += 1
    return {
        "total_nearby": len(data.capital_projects),
        **phases,
        "projects": [
            {
                "id": proj.project_id,
                "title": proj.title,
                "suburb": proj.suburb,
                "phase": proj.phase,
                "major_project": proj.major_project,
                "distance_km": proj.distance_km,
            }
            for proj in data.capital_projects[:15]
        ],
    }


EMERGENCY_SENSORS: tuple[IpswichSensorDescription[EmergencyData], ...] = (
    IpswichSensorDescription(
        key="bushfire_warnings",
        translation_key="bushfire_warnings",
        icon="mdi:fire-alert",
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        value_fn=lambda data: len(data.bushfire_warnings),
        attrs_fn=lambda data: {
            "highest_level": _highest_bushfire_level(data.bushfire_warnings),
            "warnings": [
                {
                    "id": w.unique_id,
                    "title": w.title,
                    "level": w.level,
                    "distance_km": w.distance_km,
                }
                for w in data.bushfire_warnings[:15]
            ],
        },
    ),
    IpswichSensorDescription(
        key="road_incidents",
        translation_key="road_incidents",
        icon="mdi:road-variant",
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        value_fn=lambda data: len(data.road_incidents),
        attrs_fn=lambda data: {
            "council_count": sum(
                1 for item in data.road_incidents if item.source != "tmr_road"
            ),
            "tmr_count": sum(
                1 for item in data.road_incidents if item.source == "tmr_road"
            ),
            "incidents": [
                {
                    "id": item.incident_id,
                    "source": item.source,
                    "title": item.title,
                    "suburb": item.suburb,
                    "event_type": item.event_type,
                    "distance_km": item.distance_km,
                }
                for item in data.road_incidents[:15]
            ],
        },
    ),
    IpswichSensorDescription(
        key="evacuation_centres",
        translation_key="evacuation_centres",
        icon="mdi:home-group",
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        value_fn=lambda data: sum(
            1 for centre in data.evacuation_centres if _is_centre_open(centre)
        ),
        attrs_fn=lambda data: {
            "centres": [
                {
                    "id": c.centre_id,
                    "name": c.name,
                    "suburb": c.suburb,
                    "status": c.status,
                    "capacity": c.capacity,
                    "distance_km": c.distance_km,
                }
                for c in data.evacuation_centres[:15]
            ],
        },
    ),
    IpswichSensorDescription(
        key="council_outages",
        translation_key="council_outages",
        icon="mdi:alert-circle-outline",
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        value_fn=lambda data: len(data.council_outages),
        attrs_fn=lambda data: {
            "outages": [
                {
                    "id": o.outage_id,
                    "title": o.title,
                    "type": o.outage_type,
                    "status": o.status,
                    "distance_km": o.distance_km,
                }
                for o in data.council_outages[:15]
            ],
        },
    ),
    IpswichSensorDescription(
        key="power_outages",
        translation_key="power_outages",
        icon="mdi:transmission-tower-off",
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        value_fn=lambda data: len(data.power_outages),
        attrs_fn=lambda data: {
            "customers_affected": sum(o.customers_affected for o in data.power_outages),
            "outages": [
                {
                    "event_id": o.event_id,
                    "suburb": o.suburb,
                    "cause": o.cause,
                    "status": o.status,
                    "customers_affected": o.customers_affected,
                    "restore_time": o.restore_time,
                }
                for o in data.power_outages[:15]
            ],
        },
    ),
    IpswichSensorDescription(
        key="power_outage_customers",
        translation_key="power_outage_customers",
        icon="mdi:lightning-bolt-outline",
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        value_fn=lambda data: sum(o.customers_affected for o in data.power_outages),
        attrs_fn=lambda data: {
            "outage_count": len(data.power_outages),
            "suburbs": sorted({o.suburb for o in data.power_outages if o.suburb}),
        },
    ),
    IpswichSensorDescription(
        key="disaster_bulletins",
        translation_key="disaster_bulletins",
        icon="mdi:bulletin-board",
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        value_fn=lambda data: len(data.bulletins),
        attrs_fn=lambda data: {
            "bulletins": [
                {
                    "id": b.bulletin_id,
                    "title": b.title,
                    "published": b.published,
                }
                for b in data.bulletins[:10]
            ],
        },
    ),
    IpswichSensorDescription(
        key="school_closures",
        translation_key="school_closures",
        icon="mdi:school",
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        value_fn=lambda data: len(data.school_closures),
        attrs_fn=lambda data: {
            "closures": [
                {
                    "school_name": s.school_name,
                    "suburb": s.suburb,
                    "status": s.status,
                    "reason": s.reason,
                }
                for s in data.school_closures[:15]
            ],
        },
    ),
    IpswichSensorDescription(
        key="ldcc_activation_level",
        translation_key="ldcc_activation_level",
        icon="mdi:shield-alert-outline",
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        value_fn=_ldcc_level,
        attrs_fn=lambda data: {
            "operations": [
                {
                    "id": op.operation_id,
                    "name": op.name,
                    "status": op.status,
                    "level": op.level,
                }
                for op in data.operations[:10]
            ],
        },
    ),
    IpswichSensorDescription(
        key="fire_danger_rating",
        translation_key="fire_danger_rating",
        icon="mdi:fire",
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        value_fn=lambda data: (
            data.fire_danger.rating if data.fire_danger is not None else None
        ),
        attrs_fn=lambda data: (
            {
                "district_code": data.fire_danger.district_code,
                "district_name": data.fire_danger.district_name,
                "toban": data.fire_danger.toban,
                "forecast_date": data.fire_danger.forecast_date,
                "published": data.fire_danger.published,
            }
            if data.fire_danger is not None
            else {}
        ),
    ),
    IpswichSensorDescription(
        key="weather_warnings",
        translation_key="weather_warnings",
        icon="mdi:weather-lightning-rainy",
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        value_fn=lambda data: len(data.weather_warnings),
        attrs_fn=lambda data: {
            "warnings": [
                {
                    "title": w.title,
                    "published": w.published,
                    "link": w.link,
                }
                for w in data.weather_warnings[:10]
            ],
        },
    ),
)

ENVIRONMENT_SENSORS: tuple[IpswichSensorDescription[EnvironmentData], ...] = (
    IpswichSensorDescription(
        key="temperature",
        translation_key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_ENVIRONMENT,
        device_name=DEVICE_NAME_ENVIRONMENT,
        value_fn=lambda data: (
            data.weather.air_temp if data.weather is not None else None
        ),
        attrs_fn=lambda data: (
            {
                "station_name": data.weather.station_name,
                "observed_at": (
                    data.weather.observed_at.isoformat()
                    if data.weather.observed_at is not None
                    else None
                ),
            }
            if data.weather is not None
            else {}
        ),
    ),
    IpswichSensorDescription(
        key="apparent_temperature",
        translation_key="apparent_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_ENVIRONMENT,
        device_name=DEVICE_NAME_ENVIRONMENT,
        value_fn=lambda data: (
            data.weather.apparent_temp if data.weather is not None else None
        ),
    ),
    IpswichSensorDescription(
        key="humidity",
        translation_key="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_ENVIRONMENT,
        device_name=DEVICE_NAME_ENVIRONMENT,
        value_fn=lambda data: (
            data.weather.rel_humidity if data.weather is not None else None
        ),
    ),
    IpswichSensorDescription(
        key="wind_speed",
        translation_key="wind_speed",
        device_class=SensorDeviceClass.WIND_SPEED,
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_ENVIRONMENT,
        device_name=DEVICE_NAME_ENVIRONMENT,
        value_fn=lambda data: (
            data.weather.wind_speed_kmh if data.weather is not None else None
        ),
        attrs_fn=lambda data: (
            {"wind_direction": data.weather.wind_dir}
            if data.weather is not None
            else {}
        ),
    ),
    IpswichSensorDescription(
        key="wind_gust",
        translation_key="wind_gust",
        device_class=SensorDeviceClass.WIND_SPEED,
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_ENVIRONMENT,
        device_name=DEVICE_NAME_ENVIRONMENT,
        value_fn=lambda data: (
            data.weather.wind_gust_kmh if data.weather is not None else None
        ),
    ),
    IpswichSensorDescription(
        key="pressure",
        translation_key="pressure",
        device_class=SensorDeviceClass.PRESSURE,
        native_unit_of_measurement=UnitOfPressure.HPA,
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_ENVIRONMENT,
        device_name=DEVICE_NAME_ENVIRONMENT,
        value_fn=lambda data: (
            data.weather.pressure_hpa if data.weather is not None else None
        ),
    ),
    IpswichSensorDescription(
        key="rain_since_9am",
        translation_key="rain_since_9am",
        device_class=SensorDeviceClass.PRECIPITATION,
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        device_group=DEVICE_ENVIRONMENT,
        device_name=DEVICE_NAME_ENVIRONMENT,
        value_fn=lambda data: (
            data.weather.rain_trace_mm if data.weather is not None else None
        ),
    ),
    IpswichSensorDescription(
        key="air_quality_rating",
        translation_key="air_quality_rating",
        icon="mdi:air-filter",
        device_group=DEVICE_ENVIRONMENT,
        device_name=DEVICE_NAME_ENVIRONMENT,
        value_fn=lambda data: (
            data.air_quality.overall_rating if data.air_quality is not None else None
        ),
        attrs_fn=lambda data: (
            {
                "station_name": data.air_quality.station_name,
                "station_url": data.air_quality.station_url,
                "distance_km": data.air_quality.distance_km,
                "overall_index": data.air_quality.overall_index,
                "measured_at": data.air_quality.measured_at,
                "ozone": data.air_quality.ozone,
                "no2": data.air_quality.no2,
                "so2": data.air_quality.so2,
                "visibility_km": data.air_quality.visibility_km,
            }
            if data.air_quality is not None
            else {}
        ),
    ),
    IpswichSensorDescription(
        key="pm25",
        translation_key="pm25",
        device_class=SensorDeviceClass.PM25,
        native_unit_of_measurement=CONCENTRATION_MICROGRAMS_PER_CUBIC_METER,
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_ENVIRONMENT,
        device_name=DEVICE_NAME_ENVIRONMENT,
        value_fn=lambda data: (
            data.air_quality.pm25 if data.air_quality is not None else None
        ),
        attrs_fn=lambda data: (
            {
                "station_name": data.air_quality.station_name,
                "rating": data.air_quality.pm25_rating,
            }
            if data.air_quality is not None
            else {}
        ),
    ),
    IpswichSensorDescription(
        key="pm10",
        translation_key="pm10",
        device_class=SensorDeviceClass.PM10,
        native_unit_of_measurement=CONCENTRATION_MICROGRAMS_PER_CUBIC_METER,
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_ENVIRONMENT,
        device_name=DEVICE_NAME_ENVIRONMENT,
        value_fn=lambda data: (
            data.air_quality.pm10 if data.air_quality is not None else None
        ),
        attrs_fn=lambda data: (
            {
                "station_name": data.air_quality.station_name,
                "rating": data.air_quality.pm10_rating,
            }
            if data.air_quality is not None
            else {}
        ),
    ),
    _dam_description("wivenhoe", "dam_wivenhoe"),
    _dam_description("somerset", "dam_somerset"),
    _dam_description("moogerah", "dam_moogerah"),
    _dam_description("atkinson", "dam_atkinson"),
    _dam_description("lake_manchester", "dam_lake_manchester"),
)

COMMUNITY_SENSORS: tuple[IpswichSensorDescription[CommunityData], ...] = (
    IpswichSensorDescription(
        key="capital_projects",
        translation_key="capital_projects",
        icon="mdi:excavator",
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_COMMUNITY,
        device_name=DEVICE_NAME_COMMUNITY,
        value_fn=lambda data: sum(
            1
            for proj in data.capital_projects
            if (proj.phase or "").strip().lower() not in _INACTIVE_PROJECT_PHASES
        ),
        attrs_fn=_capital_projects_attrs,
    ),
    IpswichSensorDescription(
        key="nearest_branch_library",
        translation_key="nearest_branch_library",
        icon="mdi:library",
        device_group=DEVICE_COMMUNITY,
        device_name=DEVICE_NAME_COMMUNITY,
        value_fn=lambda data: (
            data.nearest_branch_library.name
            if data.nearest_branch_library is not None
            else None
        ),
        attrs_fn=lambda data: (
            {
                "location": data.nearest_branch_library.location,
                "site_type": data.nearest_branch_library.site_type,
                "distance_km": data.nearest_branch_library.distance_km,
            }
            if data.nearest_branch_library is not None
            else {}
        ),
    ),
    IpswichSensorDescription(
        key="nearest_mobile_library",
        translation_key="nearest_mobile_library",
        icon="mdi:bus",
        device_group=DEVICE_COMMUNITY,
        device_name=DEVICE_NAME_COMMUNITY,
        value_fn=lambda data: (
            data.nearest_mobile_library.name
            if data.nearest_mobile_library is not None
            else None
        ),
        attrs_fn=lambda data: (
            {
                "location": data.nearest_mobile_library.location,
                "site_type": data.nearest_mobile_library.site_type,
                "distance_km": data.nearest_mobile_library.distance_km,
            }
            if data.nearest_mobile_library is not None
            else {}
        ),
    ),
)


class IpswichSensor[DataT](
    IpswichEntity[DataUpdateCoordinator[DataT]],
    SensorEntity,
):
    """Coordinator-backed sensor described by :class:`IpswichSensorDescription`."""

    entity_description: IpswichSensorDescription[DataT]

    def __init__(
        self,
        coordinator: DataUpdateCoordinator[DataT],
        entry_id: str,
        description: IpswichSensorDescription[DataT],
    ) -> None:
        """Initialise sensor from description."""
        super().__init__(
            coordinator=coordinator,
            entry_id=entry_id,
            group_key=description.device_group,
            device_name=description.device_name,
            unique_suffix=f"sensor_{description.key}",
        )
        self.entity_description = description

    @property
    def native_value(self) -> StateType | date | datetime:
        """Return sensor value from coordinator data."""
        data = self.coordinator.data
        if data is None:
            return None
        return self.entity_description.value_fn(data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return optional extra state attributes."""
        data = self.coordinator.data
        if data is None or self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(data)


class _IpswichWasteSensor(IpswichEntity[CommunityCoordinator], SensorEntity):
    """Manual waste-schedule sensor enabled when ``bin_day`` is configured."""

    def __init__(
        self,
        coordinator: CommunityCoordinator,
        entry_id: str,
        key: str,
        *,
        device_class: SensorDeviceClass | None = None,
        entity_category: EntityCategory | None = None,
        icon: str = "mdi:trash-can-outline",
    ) -> None:
        """Initialise a waste sensor."""
        super().__init__(
            coordinator=coordinator,
            entry_id=entry_id,
            group_key=DEVICE_WASTE,
            device_name=DEVICE_NAME_WASTE,
            unique_suffix=f"sensor_{key}",
        )
        self._key = key
        self._attr_translation_key = key
        self._attr_device_class = device_class
        self._attr_entity_category = entity_category
        self._attr_icon = icon

    @property
    def native_value(self) -> StateType | date:
        """Compute waste schedule value using Ipswich local date."""
        today = _today_local()
        bin_day = self.coordinator.bin_day
        recycle_week = self.coordinator.recycle_week
        if self._key == "next_bin_collection":
            return next_collection_date(bin_day, today)
        if self._key == "next_recycling_collection":
            return next_recycle_date(bin_day, recycle_week, today)
        if self._key == "next_organics_collection":
            return next_organics_date(bin_day, recycle_week, today)
        if self._key == "bin_day":
            return bin_day.title() if bin_day else None
        if self._key == "this_week_bins":
            return collection_type(bin_day, recycle_week, today)
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return schedule metadata attributes."""
        today = _today_local()
        bin_day = self.coordinator.bin_day
        recycle_week = self.coordinator.recycle_week
        nxt = next_collection_date(bin_day, today)
        return {
            "bin_day": bin_day,
            "recycle_week": recycle_week,
            "bins": list(this_week_bins(bin_day, recycle_week, today)),
            "days_until": (nxt - today).days if nxt is not None else None,
            "source": "manual_schedule",
        }


async def async_setup_entry(
    hass: HomeAssistant,
    entry: IpswichConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Ipswich City Council sensor entities from a config entry."""
    runtime = entry.runtime_data
    emergency: EmergencyCoordinator = runtime.emergency
    environment: EnvironmentCoordinator = runtime.environment
    community: CommunityCoordinator = runtime.community

    entities: list[SensorEntity] = [
        *(IpswichSensor(emergency, entry.entry_id, desc) for desc in EMERGENCY_SENSORS),
        *(
            IpswichSensor(environment, entry.entry_id, desc)
            for desc in ENVIRONMENT_SENSORS
        ),
        *(IpswichSensor(community, entry.entry_id, desc) for desc in COMMUNITY_SENSORS),
    ]

    if community.bin_day:
        entities.extend(
            [
                _IpswichWasteSensor(
                    community,
                    entry.entry_id,
                    "next_bin_collection",
                    device_class=SensorDeviceClass.DATE,
                ),
                _IpswichWasteSensor(
                    community,
                    entry.entry_id,
                    "bin_day",
                    entity_category=EntityCategory.DIAGNOSTIC,
                    icon="mdi:calendar-week",
                ),
                _IpswichWasteSensor(
                    community,
                    entry.entry_id,
                    "this_week_bins",
                    icon="mdi:delete-variant",
                ),
            ]
        )
        if community.recycle_week:
            entities.extend(
                [
                    _IpswichWasteSensor(
                        community,
                        entry.entry_id,
                        "next_recycling_collection",
                        device_class=SensorDeviceClass.DATE,
                        icon="mdi:recycle",
                    ),
                    _IpswichWasteSensor(
                        community,
                        entry.entry_id,
                        "next_organics_collection",
                        device_class=SensorDeviceClass.DATE,
                        icon="mdi:leaf",
                    ),
                ]
            )

    async_add_entities(entities)
