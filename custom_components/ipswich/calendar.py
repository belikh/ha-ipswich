"""Calendar entities for Ipswich City Council waste and QLD holidays."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import IpswichConfigEntry, waste
from .const import DEVICE_HOLIDAYS, DEVICE_WASTE, LOCAL_TIMEZONE
from .coordinator import CommunityCoordinator
from .entity import IpswichEntity
from .models import HolidayEvent

_BRISBANE_TZ = ZoneInfo(LOCAL_TIMEZONE)
_WASTE_LOOKAHEAD_DAYS = 30
_DEVICE_WASTE_NAME = "Ipswich Waste"
_DEVICE_HOLIDAYS_NAME = "Ipswich Holidays"


def _local_date(value: datetime) -> date:
    """Convert *value* to an Ipswich local date (Australia/Brisbane)."""
    if value.tzinfo is not None:
        return value.astimezone(_BRISBANE_TZ).date()
    return value.date()


def _today_local() -> date:
    """Return today's date in Australia/Brisbane."""
    return datetime.now(tz=_BRISBANE_TZ).date()


def _exclusive_end_date(start: date, end: date) -> date:
    """Return an exclusive end date strictly after *start* for all-day events."""
    if end > start:
        return end
    return start + timedelta(days=1)


def _holiday_to_calendar_event(holiday: HolidayEvent) -> CalendarEvent:
    """Convert a :class:`HolidayEvent` into a Home Assistant :class:`CalendarEvent`."""
    end = _exclusive_end_date(holiday.start_date, holiday.end_date)
    description = holiday.description.strip()
    if not description and holiday.kind:
        description = f"Queensland {holiday.kind} holiday"
    return CalendarEvent(
        start=holiday.start_date,
        end=end,
        summary=holiday.name,
        description=description or None,
    )


class IpswichWasteCalendar(IpswichEntity[CommunityCoordinator], CalendarEntity):
    """Calendar of kerbside general waste, recycling, and garden organics pickups."""

    _attr_has_entity_name = True
    _attr_translation_key = "waste_calendar"
    _attr_icon = "mdi:trash-can-outline"

    def __init__(self, coordinator: CommunityCoordinator, entry_id: str) -> None:
        """Initialise the waste collection calendar entity."""
        super().__init__(
            coordinator=coordinator,
            entry_id=entry_id,
            group_key=DEVICE_WASTE,
            device_name=_DEVICE_WASTE_NAME,
            unique_suffix="waste_calendar",
        )

    def _build_events(self, start: date, end: date) -> list[CalendarEvent]:
        """Build all-day waste collection events between *start* and *end* inclusive."""
        bin_day = self.coordinator.bin_day
        if not bin_day:
            return []
        raw_events = waste.upcoming_events(
            bin_day,
            self.coordinator.recycle_week,
            start,
            end,
        )
        return [
            CalendarEvent(
                start=ev.start_date,
                end=_exclusive_end_date(ev.start_date, ev.end_date),
                summary=ev.summary,
                description=ev.description,
            )
            for ev in raw_events
        ]

    @property
    def event(self) -> CalendarEvent | None:
        """Return today's or the next upcoming waste collection event."""
        today = _today_local()
        events = self._build_events(
            today, today + timedelta(days=_WASTE_LOOKAHEAD_DAYS)
        )
        return events[0] if events else None

    async def async_get_events(
        self,
        hass: HomeAssistant,
        start_date: datetime,
        end_date: datetime,
    ) -> list[CalendarEvent]:
        """Return all waste collection events within the requested date range."""
        return self._build_events(_local_date(start_date), _local_date(end_date))


class IpswichHolidaysCalendar(IpswichEntity[CommunityCoordinator], CalendarEntity):
    """Calendar of Queensland public holidays and state school holiday periods."""

    _attr_has_entity_name = True
    _attr_translation_key = "holidays_calendar"
    _attr_icon = "mdi:calendar-star"

    def __init__(self, coordinator: CommunityCoordinator, entry_id: str) -> None:
        """Initialise the Queensland holidays calendar entity."""
        super().__init__(
            coordinator=coordinator,
            entry_id=entry_id,
            group_key=DEVICE_HOLIDAYS,
            device_name=_DEVICE_HOLIDAYS_NAME,
            unique_suffix="holidays_calendar",
        )

    def _sorted_holidays(self) -> list[HolidayEvent]:
        """Return all public and school holidays sorted by start date."""
        data = self.coordinator.data
        if data is None:
            return []
        combined = [*data.public_holidays, *data.school_holidays]
        combined.sort(key=lambda ev: (ev.start_date, ev.end_date, ev.name))
        return combined

    @property
    def event(self) -> CalendarEvent | None:
        """Return the active or next upcoming Queensland holiday event."""
        today = _today_local()
        for holiday in self._sorted_holidays():
            end = _exclusive_end_date(holiday.start_date, holiday.end_date)
            if end > today:
                return _holiday_to_calendar_event(holiday)
        return None

    async def async_get_events(
        self,
        hass: HomeAssistant,
        start_date: datetime,
        end_date: datetime,
    ) -> list[CalendarEvent]:
        """Return all holiday events overlapping the requested date range."""
        window_start = _local_date(start_date)
        window_end = _local_date(end_date)
        if window_end < window_start:
            return []

        events: list[CalendarEvent] = []
        for holiday in self._sorted_holidays():
            end = _exclusive_end_date(holiday.start_date, holiday.end_date)
            if end > window_start and holiday.start_date <= window_end:
                events.append(_holiday_to_calendar_event(holiday))
        return events


async def async_setup_entry(
    hass: HomeAssistant,
    entry: IpswichConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Ipswich City Council calendar entities from a config entry."""
    coordinator = entry.runtime_data.community
    entities: list[CalendarEntity] = [
        IpswichHolidaysCalendar(coordinator, entry.entry_id)
    ]
    if coordinator.bin_day:
        entities.append(IpswichWasteCalendar(coordinator, entry.entry_id))
    async_add_entities(entities)
