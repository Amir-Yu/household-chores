"""Storage, the once-a-minute tick and reminders."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import date, datetime, timedelta
import logging

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util, slugify

from .const import DOMAIN, REMINDER_MESSAGE, SIGNAL_CHANGED
from .history import due_turns, entry, prune
from .models import Chore, ChoreError, chore_from_dict, chore_from_input, chore_to_dict
from .schedule import Turn, occurs_on, turns_between

_LOGGER = logging.getLogger(__name__)

REMINDER_WINDOW = timedelta(minutes=2)
KEEP_OVERRIDE_DAYS = 31


def chore_store(hass: HomeAssistant) -> Store[dict]:
    return Store(hass, 1, DOMAIN)


class ChoreManager:
    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.chores: dict[str, Chore] = {}
        self.history: list[dict] = []
        self.muted: set[str] = set()  # people who want no reminders
        self._processed_until: datetime = dt_util.now()
        self._day: date = self._processed_until.date()
        self._store = chore_store(hass)
        self._lock = asyncio.Lock()
        self._listeners: list[Callable[[], None]] = []

    async def async_load(self) -> None:
        data = await self._store.async_load()
        if data is None:
            await self._async_write()
            return
        self.chores = {c["id"]: chore_from_dict(c) for c in data["chores"]}
        self.history = data["history"]
        self.muted = set(data.get("muted", []))
        self._processed_until = dt_util.parse_datetime(data["processed_until"], raise_on_error=True)

    @callback
    def async_start(self) -> CALLBACK_TYPE:
        unsubscribe = async_track_time_change(self.hass, self.async_tick, second=0)
        self.hass.async_create_task(self.async_tick(dt_util.now()))
        return unsubscribe

    @callback
    def add_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def person_name(self, person_id: str | None) -> str | None:
        state = self.hass.states.get(person_id) if person_id else None
        return state.name if state else None

    def phone_services(self, person_id: str) -> list[str]:
        state = self.hass.states.get(person_id)
        registry = er.async_get(self.hass)
        services = []
        for tracker in (state.attributes.get("device_trackers", []) if state else []):
            item = registry.async_get(tracker)
            if not item or not item.config_entry_id:
                continue
            config = self.hass.config_entries.async_get_entry(item.config_entry_id)
            if not config or config.domain != "mobile_app" or not config.data.get("device_name"):
                continue
            service = f"mobile_app_{slugify(config.data['device_name'])}"
            if self.hass.services.has_service("notify", service):
                services.append(service)
        return services

    def people(self) -> list[dict]:
        return sorted(
            ({"id": s.entity_id, "name": s.name, "has_phone": bool(self.phone_services(s.entity_id)),
              "notify": s.entity_id not in self.muted}
             for s in self.hass.states.async_all("person")),
            key=lambda p: p["name"].casefold())

    async def async_tick(self, now: datetime) -> None:
        now = dt_util.as_local(now)
        async with self._lock:
            changed, reminders = self._process(now)
            if changed:
                await self._async_write()
        if changed:
            self._notify_listeners()
        await self._async_remind(reminders)

    async def async_save(self, data: dict) -> Chore:
        def change(now: datetime) -> Chore:
            chore_id = data.get("id")
            if chore_id is not None and not isinstance(chore_id, str):
                raise ChoreError("This chore no longer exists.")
            previous = self.chores.get(chore_id) if chore_id else None
            if chore_id and previous is None:
                raise ChoreError("This chore no longer exists.")
            chore = chore_from_input(data, now.date(), previous, now.time())
            self.chores[chore.id] = chore
            return chore

        return await self._async_change(change)

    async def async_delete(self, chore_id: str) -> None:
        def change(now: datetime) -> None:
            if self.chores.pop(chore_id, None) is None:
                raise ChoreError("This chore no longer exists.")

        await self._async_change(change)

    async def async_set_turn(
        self, chore_id: str, day: date, slot_id: str, person_id: str | None
    ) -> None:
        """Change one turn. "" means nobody, None goes back to the rota."""
        def change(now: datetime) -> None:
            chore = self.chores.get(chore_id)
            slot = next((s for s in chore.slots if s.id == slot_id), None) if chore else None
            if chore is None or slot is None or not occurs_on(chore, day):
                raise ChoreError("There is no such turn.")
            started = datetime.combine(day, slot.time, tzinfo=now.tzinfo) <= now
            if started or self._recorded(day, chore_id, slot_id):
                raise ChoreError("That turn has already started.")
            if person_id and not (person_id.startswith("person.") and self.hass.states.get(person_id)):
                raise ChoreError("Unknown person.")
            key = f"{day.isoformat()}|{slot_id}"
            if person_id is None:
                chore.overrides.pop(key, None)
            else:
                chore.overrides[key] = person_id

        await self._async_change(change)

    async def async_set_notify(self, person_id: str, enabled: bool) -> None:
        def change(now: datetime) -> None:
            if not (person_id.startswith("person.") and self.hass.states.get(person_id)):
                raise ChoreError("Unknown person.")
            if enabled:
                self.muted.discard(person_id)
            else:
                self.muted.add(person_id)

        await self._async_change(change)

    def recorded_and_planned(self, start: date, end: date) -> list[dict]:
        """Turns from start to end: history, then the rota for those not yet recorded."""
        first, last = start.isoformat(), end.isoformat()
        turns = [e for e in self.history if first <= e["date"] <= last]
        zone = self._processed_until.tzinfo
        for chore in self.chores.values():
            for turn in turns_between(chore, start, end):
                if (datetime.combine(turn.date, turn.time, tzinfo=zone) > self._processed_until
                        and not self._recorded(turn.date, turn.chore_id, turn.slot_id)):
                    turns.append(entry(turn, self.person_name(turn.person_id), None))
        return turns

    async def _async_change(self, change):
        reminders: list[tuple[Turn, str]] = []
        try:
            async with self._lock:
                now = dt_util.now()
                # Record what the old rota says before it changes.
                _, reminders = self._process(now)
                try:
                    return change(now)
                finally:
                    await self._async_write()
        finally:
            # Also after a rejected change: those turns are already recorded.
            self._notify_listeners()
            await self._async_remind(reminders)

    def _recorded(self, day: date, chore_id: str, slot_id: str) -> bool:
        key = (day.isoformat(), chore_id, slot_id)
        return any((e["date"], e["chore_id"], e["slot_id"]) == key for e in reversed(self.history))

    def _process(self, now: datetime) -> tuple[bool, list[tuple[Turn, str]]]:
        """Record turns that are due. Returns (anything changed, reminders to send)."""
        changed, reminders = False, []
        # A clock that goes backwards must not record turns twice.
        if now > self._processed_until:
            for when, turn in due_turns(list(self.chores.values()), self._processed_until, now):
                if self._recorded(turn.date, turn.chore_id, turn.slot_id):
                    continue
                changed = True
                self.history.append(entry(
                    turn, self.person_name(turn.person_id), self.person_name(turn.rota_person_id)))
                chore = self.chores[turn.chore_id]
                if (chore.reminders and turn.person_id and turn.person_id not in self.muted
                        and now - when < REMINDER_WINDOW):
                    reminders.append((turn, turn.person_id))
            self._processed_until = now
        today = now.date()
        if today != self._day:
            self._day = today
            changed = True
        for chore_id, chore in list(self.chores.items()):
            if chore.repeat == "once" and chore.date < today:
                del self.chores[chore_id]
                changed = True
                continue
            oldest = (today - timedelta(days=KEEP_OVERRIDE_DAYS)).isoformat()
            for key in [k for k in chore.overrides if k < oldest]:
                del chore.overrides[key]
                changed = True
        if changed:
            self.history = prune(self.history, today)
        return changed, reminders

    async def _async_write(self) -> None:
        # Only written when something changed: a span with no due turns is safe to replay.
        await self._store.async_save({
            "chores": [chore_to_dict(c) for c in self.chores.values()],
            "history": self.history,
            "muted": sorted(self.muted),
            "processed_until": self._processed_until.isoformat(),
        })

    @callback
    def _notify_listeners(self) -> None:
        for listener in list(self._listeners):
            listener()
        async_dispatcher_send(self.hass, SIGNAL_CHANGED)

    async def _async_remind(self, reminders: list[tuple[Turn, str]]) -> None:
        async def send(service: str, turn: Turn) -> None:
            try:
                await self.hass.services.async_call(
                    "notify", service,
                    {"title": turn.chore_name,
                     "message": REMINDER_MESSAGE.format(slot=turn.slot_name)},
                    blocking=True)
            except Exception:  # one unreachable phone must not stop the others
                _LOGGER.warning("Reminder through notify.%s failed", service, exc_info=True)

        await asyncio.gather(*(send(service, turn) for turn, person in reminders
                               for service in self.phone_services(person)))
