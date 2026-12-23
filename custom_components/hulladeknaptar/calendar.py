"""The collection days as a calendar."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .entity import WasteEntity
from .schedule import names


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([WasteCalendar(entry.runtime_data, entry, "naptar", "mdi:calendar-month")])


class WasteCalendar(WasteEntity, CalendarEntity):
    @property
    def event(self) -> CalendarEvent | None:
        coming = self.manager.next()
        return _event(*coming) if coming else None

    async def async_get_events(self, hass: HomeAssistant, start_date: datetime, end_date: datetime) -> list[CalendarEvent]:
        start, end = dt_util.as_local(start_date).date(), dt_util.as_local(end_date)
        # an end at midnight does not include that day
        last = (end - timedelta(microseconds=1)).date()
        return [_event(d, k) for d, k in self.manager.days.items() if start <= d <= last]


def _event(day: date, kinds: list[str]) -> CalendarEvent:
    return CalendarEvent(start=day, end=day + timedelta(days=1), summary=names(kinds), uid=f"hulladeknaptar-{day}")
