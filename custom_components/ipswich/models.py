"""Domain data models for the Ipswich City Council integration."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .client import IpswichClient
    from .coordinator import (
        CommunityCoordinator,
        EmergencyCoordinator,
        EnvironmentCoordinator,
    )


@dataclass(frozen=True)
class WasteEvent:
    """One scheduled kerbside waste collection event for calendar display."""

    start_date: date
    end_date: date
    summary: str
    description: str
    bins: tuple[str, ...]


@dataclass(frozen=True)
class BushfireWarning:
    """Active Queensland Fire Department bushfire warning."""

    unique_id: str
    title: str
    level: str
    call_to_action: str | None
    text: str | None
    latitude: float
    longitude: float
    distance_km: float


@dataclass(frozen=True)
class RoadIncident:
    """Local Council road closure or TMR QLDTraffic incident."""

    incident_id: str
    source: str
    title: str
    road: str | None
    suburb: str | None
    status: str | None
    reason: str | None
    event_type: str | None
    impact_type: str | None
    delay: str | None
    description: str | None
    advice: str | None
    latitude: float
    longitude: float
    distance_km: float
    last_updated: str | None = None


@dataclass(frozen=True)
class EvacuationCentre:
    """Ipswich Disaster Dashboard evacuation centre."""

    centre_id: str
    name: str
    suburb: str | None
    address: str | None
    status: str | None
    capacity: str | None
    details: str | None
    latitude: float | None = None
    longitude: float | None = None
    distance_km: float | None = None


@dataclass(frozen=True)
class CouncilOutage:
    """Council IMS utility or service outage feature."""

    outage_id: str
    title: str
    outage_type: str | None
    status: str | None
    description: str | None
    latitude: float | None = None
    longitude: float | None = None
    distance_km: float | None = None


@dataclass(frozen=True)
class PowerOutage:
    """Energex unplanned power outage within Ipswich City."""

    event_id: str
    suburb: str | None
    cause: str | None
    status: str | None
    customers_affected: int
    restore_time: str | None
    streets: tuple[str, ...] = ()


@dataclass(frozen=True)
class DisasterBulletin:
    """Active emergency notice board bulletin from Ipswich Disaster Dashboard."""

    bulletin_id: str
    title: str
    message: str | None
    published: str | None


@dataclass(frozen=True)
class DisasterOperation:
    """Active LDCC operation or activation level entry."""

    operation_id: str
    name: str
    status: str | None
    level: str | None
    details: str | None = None


@dataclass(frozen=True)
class SchoolClosure:
    """Queensland state school closure entry affecting Ipswich."""

    school_name: str
    suburb: str | None
    lga: str | None
    status: str | None
    reason: str | None
    valid_at: str | None = None


@dataclass(frozen=True)
class FireDangerRating:
    """Fire danger rating for the Southeast Coast district (QLD_FW015)."""

    district_code: str
    district_name: str
    rating: str
    toban: str | None = None
    forecast_date: str | None = None
    published: str | None = None


@dataclass(frozen=True)
class WeatherWarning:
    """Queensland weather warning item from BoM RSS."""

    title: str
    link: str | None
    published: str | None
    guid: str | None


@dataclass(frozen=True)
class WeatherObservation:
    """Latest BoM surface observation from Amberley (station 94568)."""

    station_name: str
    latitude: float | None
    longitude: float | None
    observed_at: datetime | None
    air_temp: float | None = None
    apparent_temp: float | None = None
    rel_humidity: int | None = None
    wind_dir: str | None = None
    wind_speed_kmh: int | None = None
    wind_gust_kmh: int | None = None
    pressure_hpa: float | None = None
    rain_trace_mm: float | None = None


@dataclass(frozen=True)
class AirQualityReading:
    """Nearest Queensland DESI hourly air quality station reading."""

    station_name: str
    station_url: str | None
    latitude: float
    longitude: float
    distance_km: float
    measured_at: str | None
    overall_rating: str | None
    overall_index: float | None
    pm25: float | None = None
    pm25_rating: str | None = None
    pm10: float | None = None
    pm10_rating: str | None = None
    ozone: float | None = None
    no2: float | None = None
    so2: float | None = None
    visibility_km: float | None = None


@dataclass(frozen=True)
class DamLevel:
    """Seqwater dam storage reading."""

    key: str
    name: str
    percentage: float
    volume_ml: float | None = None
    capacity_ml: float | None = None
    last_updated: str | None = None
    source_id: str | None = None


@dataclass(frozen=True)
class CapitalProject:
    """Ipswich City Council capital or infrastructure project."""

    project_id: str
    title: str
    suburb: str | None
    reference: str | None
    phase: str | None
    status: str | None
    description: str | None
    major_project: bool
    managed_by: str | None
    divisions: tuple[str, ...]
    latitude: float
    longitude: float
    distance_km: float
    date_updated: str | None = None


@dataclass(frozen=True)
class LibrarySite:
    """Ipswich City Council branch library or mobile library stop."""

    name: str
    site_type: str
    location: str | None
    latitude: float
    longitude: float
    distance_km: float


@dataclass(frozen=True)
class HolidayEvent:
    """Queensland public holiday or state school holiday period."""

    name: str
    start_date: date
    end_date: date
    kind: str
    description: str = ""


@dataclass(frozen=True)
class EmergencyData:
    """Aggregated fast-cadence emergency, outage, road, and warning data."""

    bushfire_warnings: tuple[BushfireWarning, ...] = ()
    road_incidents: tuple[RoadIncident, ...] = ()
    evacuation_centres: tuple[EvacuationCentre, ...] = ()
    council_outages: tuple[CouncilOutage, ...] = ()
    power_outages: tuple[PowerOutage, ...] = ()
    bulletins: tuple[DisasterBulletin, ...] = ()
    operations: tuple[DisasterOperation, ...] = ()
    school_closures: tuple[SchoolClosure, ...] = ()
    fire_danger: FireDangerRating | None = None
    weather_warnings: tuple[WeatherWarning, ...] = ()


@dataclass(frozen=True)
class EnvironmentData:
    """Aggregated medium-cadence weather, air quality, and Seqwater dam data."""

    weather: WeatherObservation | None = None
    air_quality: AirQualityReading | None = None
    dams: dict[str, DamLevel] = field(default_factory=dict)


@dataclass(frozen=True)
class CommunityData:
    """Aggregated slow-cadence capital projects, libraries, and QLD holidays."""

    capital_projects: tuple[CapitalProject, ...] = ()
    nearest_branch_library: LibrarySite | None = None
    nearest_mobile_library: LibrarySite | None = None
    public_holidays: tuple[HolidayEvent, ...] = ()
    school_holidays: tuple[HolidayEvent, ...] = ()


@dataclass
class IpswichRuntimeData:
    """Runtime data stored on the Home Assistant config entry."""

    client: IpswichClient
    emergency: EmergencyCoordinator
    environment: EnvironmentCoordinator
    community: CommunityCoordinator
