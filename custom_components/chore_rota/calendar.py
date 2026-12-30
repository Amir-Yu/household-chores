"""A read-only calendar of who is on duty."""
from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import NAME, NOBODY
from .history import KEEP_DAYS
from .manager import ChoreManager
from .schedule import LOOK_AHEAD_DAYS

# A turn has a start time only.
EVENT_LENGTH = timedelta(minutes=30)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([ChoreCalendar(entry.runtime_data, entry.entry_id)])


class ChoreCalendar(CalendarEntity):
    _attr_should_poll = False
    _attr_name = NAME

    def __init__(self, manager: ChoreManager, entry_id: str) -> None:
        self.manager = manager
        self._attr_unique_id = f"{entry_id}_calendar"

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.manager.add_listener(self.async_write_ha_state))

    def _events(self, start: datetime, end: datetime) -> list[CalendarEvent]:
        """Events that overlap start..end. Past turns are as recorded, later ones as planned."""
        today = dt_util.now().date()
        first = max((start - EVENT_LENGTH).date(), today - timedelta(days=KEEP_DAYS))
        last = min(end.date(), today + timedelta(days=KEEP_DAYS))
        events = []
        for turn in self.manager.recorded_and_planned(first, last):
            if not turn["person_id"]:
                continue
            begins = datetime.combine(
                datetime.fromisoformat(turn["date"]), datetime.strptime(turn["time"], "%H:%M").time(),
                tzinfo=dt_util.get_default_time_zone())
            ends = begins + EVENT_LENGTH
            if begins < end and ends > start:
                events.append(CalendarEvent(
                    start=begins, end=ends, description=turn["slot_name"],
                    summary=f"{turn['chore_name']}: {turn['person_name'] or NOBODY}"))
        return sorted(events, key=lambda e: (e.start, e.summary.casefold()))

    @property
    def event(self) -> CalendarEvent | None:
        """The turn going on now, or the next one."""
        now = dt_util.now()
        return next(iter(self._events(now, now + timedelta(days=LOOK_AHEAD_DAYS))), None)

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        return self._events(dt_util.as_local(start_date), dt_util.as_local(end_date))
