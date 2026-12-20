"""Async API client for Ipswich City Council and Queensland public data feeds.

Every endpoint used here is public, token-free, and empirically verified:
- Ipswich City Council Traffic Dashboard (``imsRoad`` and ``tmrRoadData``)
- Ipswich Disaster Dashboard (``roads``, ``evacuation_centres``, ``outages``,
  ``operations``, ``bulletins``, ``energex_unplanned_power_outages``,
  ``qld_school_closures``, ``fire_danger_rating_v2`` / v1)
- Queensland Fire Department (QFD) live bushfire warnings GeoJSON
- Bureau of Meteorology (BoM) QLD warnings RSS and Amberley observations
- Queensland DESI SEQ hourly air quality XML
- Seqwater dam levels HTML (Wivenhoe, Somerset, Moogerah, Atkinson,
  Lake Manchester)
- Ipswich City Council Capital & Infrastructure Projects GeoJSON
- Ipswich Library and Mobile Library Sites GeoJSON (data.gov.au CKAN)
- Nager.Date Australian public holidays JSON (filtered to QLD)
- Queensland Department of Education school holidays ICS
"""

from __future__ import annotations

import asyncio
import logging
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from typing import Any

from aiohttp import ClientError, ClientResponseError, ClientSession, ClientTimeout

from .const import (
    HTTP_MAX_RETRIES,
    HTTP_RETRY_BACKOFF_SECONDS,
    HTTP_TIMEOUT_SECONDS,
    MAX_CONCURRENT_REQUESTS,
    URL_BOM_AMBERLEY_OBS,
    URL_BOM_WARNINGS_QLD_RSS,
    URL_CAPITAL_PROJECTS,
    URL_COUNCIL_OUTAGES,
    URL_DISASTER_BULLETINS,
    URL_DISASTER_OPERATIONS,
    URL_DISASTER_ROADS,
    URL_ENERGEX_OUTAGES,
    URL_EVACUATION_CENTRES,
    URL_FIRE_DANGER_V1,
    URL_FIRE_DANGER_V2,
    URL_LIBRARIES_GEOJSON,
    URL_NAGER_HOLIDAYS,
    URL_QFD_BUSHFIRE,
    URL_QLD_AIR_QUALITY_SEQ,
    URL_QLD_SCHOOL_CLOSURES,
    URL_QLD_SCHOOL_HOLIDAYS_ICS,
    URL_SEQWATER_DAMS,
    URL_TRAFFIC_IMS_ROAD,
    URL_TRAFFIC_TMR_ROAD,
)
from .models import (
    AirQualityReading,
    BushfireWarning,
    CapitalProject,
    CouncilOutage,
    DamLevel,
    DisasterBulletin,
    DisasterOperation,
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
from .parsers import (
    parse_air_quality_xml,
    parse_bom_observation,
    parse_bom_warnings_rss,
    parse_bushfire_warnings,
    parse_capital_projects,
    parse_council_outages,
    parse_disaster_bulletins,
    parse_disaster_operations,
    parse_disaster_roads,
    parse_energex_outages,
    parse_evacuation_centres,
    parse_fire_danger_rating,
    parse_ims_road_incidents,
    parse_libraries_geojson,
    parse_nager_holidays,
    parse_school_closures,
    parse_school_holidays_ics,
    parse_seqwater_dams_html,
    parse_tmr_road_incidents,
)

_LOGGER = logging.getLogger(__name__)
_RETRYABLE_STATUSES = frozenset({429, 500, 502, 503, 504})
_USER_AGENT = "HomeAssistant-Ipswich/1.0 (+https://github.com/belikh/ha-ipswich)"


class IpswichApiError(Exception):
    """Raised when an upstream Ipswich or Queensland Open Data request fails."""


def _is_retryable(err: Exception) -> bool:
    """Return True when *err* is a transient network or server error."""
    if isinstance(err, ClientResponseError):
        return err.status in _RETRYABLE_STATUSES
    return isinstance(err, (ClientError, TimeoutError))


class IpswichClient:
    """Bounded async HTTP client for Ipswich and Queensland public data feeds."""

    def __init__(
        self,
        session: ClientSession,
        *,
        max_retries: int = HTTP_MAX_RETRIES,
        retry_backoff_seconds: float = HTTP_RETRY_BACKOFF_SECONDS,
    ) -> None:
        """Initialise with a shared aiohttp session and retry settings."""
        self._session = session
        self._timeout = ClientTimeout(total=HTTP_TIMEOUT_SECONDS)
        self._semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)
        self._max_retries = max(0, max_retries)
        self._retry_backoff = max(0.0, retry_backoff_seconds)

    async def _request(self, url: str, *, as_json: bool) -> Any:
        """Execute a bounded, timed HTTP GET with backoff on transient failures."""
        headers = {"User-Agent": _USER_AGENT}
        last_err: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                async with (
                    self._semaphore,
                    self._session.get(
                        url,
                        timeout=self._timeout,
                        headers=headers,
                    ) as response,
                ):
                    response.raise_for_status()
                    if as_json:
                        return await response.json(content_type=None)
                    return await response.text()
            except (ClientError, TimeoutError, ValueError) as err:
                last_err = err
                should_retry = (
                    attempt < self._max_retries
                    and _is_retryable(err)
                    and not isinstance(err, ValueError)
                )
                if not should_retry:
                    break
                delay = self._retry_backoff * (2**attempt)
                _LOGGER.debug(
                    "Retrying %s after attempt %d failed (%s) in %.2fs",
                    url,
                    attempt + 1,
                    err,
                    delay,
                )
                if delay > 0:
                    await asyncio.sleep(delay)
        raise IpswichApiError(f"Request failed for {url}: {last_err}") from last_err

    async def _get_json(self, url: str) -> Any:
        """Fetch and decode JSON from *url*."""
        return await self._request(url, as_json=True)

    async def _get_text(self, url: str) -> str:
        """Fetch UTF-8 text from *url*."""
        return str(await self._request(url, as_json=False))

    # ------------------------------------------------------------------
    # Emergency: roads, bushfires, evac centres, outages, alerts
    # ------------------------------------------------------------------

    async def fetch_road_incidents(
        self,
        lat: float,
        lon: float,
        radius_km: float,
    ) -> list[RoadIncident]:
        """Fetch and deduplicate Council IMS, TMR, and Disaster Dashboard roads."""
        road_results = await asyncio.gather(
            self._get_json(URL_TRAFFIC_IMS_ROAD),
            self._get_json(URL_TRAFFIC_TMR_ROAD),
            self._get_json(URL_DISASTER_ROADS),
            return_exceptions=True,
        )
        ims_res: Any = road_results[0]
        tmr_res: Any = road_results[1]
        dash_res: Any = road_results[2]
        if all(isinstance(res, BaseException) for res in road_results):
            raise IpswichApiError(f"All road incident sources failed: {ims_res}")

        incidents: list[RoadIncident] = []
        seen: set[tuple[str, str]] = set()

        def _add(items: list[RoadIncident]) -> None:
            for inc in items:
                key = (inc.source, inc.incident_id)
                if key not in seen:
                    seen.add(key)
                    incidents.append(inc)

        if not isinstance(ims_res, BaseException):
            _add(parse_ims_road_incidents(ims_res, lat, lon, radius_km))
        if not isinstance(tmr_res, BaseException):
            _add(parse_tmr_road_incidents(tmr_res, lat, lon, radius_km))
        if not isinstance(dash_res, BaseException):
            _add(parse_disaster_roads(dash_res, lat, lon, radius_km))

        incidents.sort(key=lambda item: item.distance_km)
        return incidents

    async def fetch_bushfire_warnings(
        self,
        lat: float,
        lon: float,
        radius_km: float,
    ) -> list[BushfireWarning]:
        """Fetch QFD live bushfire warnings within *radius_km*."""
        payload = await self._get_json(URL_QFD_BUSHFIRE)
        return parse_bushfire_warnings(payload, lat, lon, radius_km)

    async def fetch_evacuation_centres(
        self,
        lat: float,
        lon: float,
    ) -> list[EvacuationCentre]:
        """Fetch evacuation centres from the Ipswich Disaster Dashboard."""
        payload = await self._get_json(URL_EVACUATION_CENTRES)
        return parse_evacuation_centres(payload, lat, lon)

    async def fetch_council_outages(
        self,
        lat: float,
        lon: float,
        radius_km: float,
    ) -> list[CouncilOutage]:
        """Fetch Ipswich Council IMS service outages."""
        payload = await self._get_json(URL_COUNCIL_OUTAGES)
        return parse_council_outages(payload, lat, lon, radius_km)

    async def fetch_power_outages(self) -> list[PowerOutage]:
        """Fetch Energex unplanned power outages filtered to Ipswich City."""
        payload = await self._get_json(URL_ENERGEX_OUTAGES)
        return parse_energex_outages(payload)

    async def fetch_bulletins(self) -> list[DisasterBulletin]:
        """Fetch emergency notice board bulletins from the Disaster Dashboard."""
        payload = await self._get_json(URL_DISASTER_BULLETINS)
        return parse_disaster_bulletins(payload)

    async def fetch_operations(self) -> list[DisasterOperation]:
        """Fetch LDCC activation status from the Disaster Dashboard."""
        payload = await self._get_json(URL_DISASTER_OPERATIONS)
        return parse_disaster_operations(payload)

    async def fetch_school_closures(self) -> list[SchoolClosure]:
        """Fetch Queensland state school closures affecting Ipswich City."""
        payload = await self._get_json(URL_QLD_SCHOOL_CLOSURES)
        return parse_school_closures(payload)

    async def fetch_fire_danger_rating(self) -> FireDangerRating | None:
        """Fetch Southeast Coast fire danger rating (v2 primary, v1 TOBAN fallback)."""
        fdr_results = await asyncio.gather(
            self._get_json(URL_FIRE_DANGER_V2),
            self._get_json(URL_FIRE_DANGER_V1),
            return_exceptions=True,
        )
        v2_res: Any = fdr_results[0]
        v1_res: Any = fdr_results[1]
        if isinstance(v2_res, BaseException) and isinstance(v1_res, BaseException):
            raise IpswichApiError(f"Fire danger rating fetch failed: {v2_res}")
        return parse_fire_danger_rating(
            None if isinstance(v2_res, BaseException) else v2_res,
            None if isinstance(v1_res, BaseException) else v1_res,
        )

    async def fetch_weather_warnings(self) -> list[WeatherWarning]:
        """Fetch BoM Queensland weather warnings RSS items."""
        xml_text = await self._get_text(URL_BOM_WARNINGS_QLD_RSS)
        try:
            return parse_bom_warnings_rss(xml_text)
        except (ValueError, ET.ParseError) as err:
            raise IpswichApiError(f"Invalid BoM warnings XML: {err}") from err

    # ------------------------------------------------------------------
    # Environment: BoM Amberley, DESI Air Quality, Seqwater dams
    # ------------------------------------------------------------------

    async def fetch_weather_observation(self) -> WeatherObservation | None:
        """Fetch latest BoM surface observation for Amberley (station 94568)."""
        payload = await self._get_json(URL_BOM_AMBERLEY_OBS)
        return parse_bom_observation(payload)

    async def fetch_air_quality(
        self,
        lat: float,
        lon: float,
    ) -> AirQualityReading | None:
        """Fetch QLD DESI SEQ air quality XML and return the nearest station."""
        xml_text = await self._get_text(URL_QLD_AIR_QUALITY_SEQ)
        try:
            return parse_air_quality_xml(xml_text, lat, lon)
        except (ValueError, ET.ParseError) as err:
            raise IpswichApiError(f"Invalid air quality XML: {err}") from err

    async def fetch_dam_levels(self) -> dict[str, DamLevel]:
        """Fetch Seqwater dam storage readings for Ipswich supply dams."""
        html_text = await self._get_text(URL_SEQWATER_DAMS)
        return parse_seqwater_dams_html(html_text)

    # ------------------------------------------------------------------
    # Community: capital projects, libraries, QLD holidays
    # ------------------------------------------------------------------

    async def fetch_capital_projects(
        self,
        lat: float,
        lon: float,
        radius_km: float,
    ) -> list[CapitalProject]:
        """Fetch Ipswich Council capital infrastructure projects within *radius_km*."""
        payload = await self._get_json(URL_CAPITAL_PROJECTS)
        return parse_capital_projects(payload, lat, lon, radius_km)

    async def fetch_libraries(
        self,
        lat: float,
        lon: float,
    ) -> tuple[LibrarySite | None, LibrarySite | None]:
        """Fetch nearest branch library and mobile library stop."""
        payload = await self._get_json(URL_LIBRARIES_GEOJSON)
        return parse_libraries_geojson(payload, lat, lon)

    async def fetch_public_holidays(
        self,
        year: int | None = None,
    ) -> list[HolidayEvent]:
        """Fetch Queensland public holidays for *year* and *year + 1*."""
        base_year = year if year is not None else datetime.now(tz=UTC).year
        results = await asyncio.gather(
            self._get_json(URL_NAGER_HOLIDAYS.format(year=base_year)),
            self._get_json(URL_NAGER_HOLIDAYS.format(year=base_year + 1)),
            return_exceptions=True,
        )
        events: list[HolidayEvent] = []
        errors: list[BaseException] = []
        for res in results:
            if isinstance(res, BaseException):
                errors.append(res)
            else:
                events.extend(parse_nager_holidays(res))
        if len(errors) == len(results):
            raise IpswichApiError(f"Public holiday fetch failed: {errors[0]}")
        events.sort(key=lambda ev: (ev.start_date, ev.name))
        return events

    async def fetch_school_holidays(self) -> list[HolidayEvent]:
        """Fetch QLD state school holidays ICS feed."""
        ics_text = await self._get_text(URL_QLD_SCHOOL_HOLIDAYS_ICS)
        return parse_school_holidays_ics(ics_text)
