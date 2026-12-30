"""One sensor per chore: who is on duty."""
from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN, NOBODY
from .manager import ChoreManager
from .payload import turn_payload
from .schedule import LOOK_AHEAD_DAYS, Turn, current_turn, turns_between

UPCOMING = 5


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    manager: ChoreManager = entry.runtime_data
    entities: dict[str, ChoreSensor] = {}

    @callback
    def sync() -> None:
        new = [ChoreSensor(manager, i) for i in manager.chores if i not in entities]
        entities.update({e.chore_id: e for e in new})
        if new:
            async_add_entities(new)
        registry = er.async_get(hass)
        for chore_id in [i for i in entities if i not in manager.chores]:
            del entities[chore_id]
        for item in er.async_entries_for_config_entry(registry, entry.entry_id):
            if item.domain == "sensor" and item.unique_id not in manager.chores:
                registry.async_remove(item.entity_id)
        for entity in entities.values():
            if entity.hass:
                entity.async_write_ha_state()

    entry.async_on_unload(manager.add_listener(sync))
    sync()


class ChoreSensor(SensorEntity):
    _attr_should_poll = False
    _attr_icon = "mdi:account-check"

    def __init__(self, manager: ChoreManager, chore_id: str) -> None:
        self.manager = manager
        self.chore_id = chore_id
        self._attr_unique_id = chore_id

    @property
    def name(self) -> str:
        chore = self.manager.chores.get(self.chore_id)
        return chore.name if chore else DOMAIN

    def _current(self) -> Turn | None:
        chore = self.manager.chores.get(self.chore_id)
        return current_turn(chore, dt_util.now()) if chore else None

    @property
    def native_value(self) -> str | None:
        turn = self._current()
        if turn is None:
            return None
        return self.manager.person_name(turn.person_id) or NOBODY

    @property
    def extra_state_attributes(self) -> dict:
        turn = self._current()
        if turn is None:
            return {}
        now: datetime = dt_util.now()
        chore = self.manager.chores[self.chore_id]
        ahead = turns_between(chore, now.date(), now.date() + timedelta(days=LOOK_AHEAD_DAYS))
        upcoming = [t for t in ahead if (t.date, t.time) > (now.date(), now.time())]
        return {
            "date": turn.date.isoformat(), "time": turn.time.strftime("%H:%M"),
            "slot": turn.slot_name,
            "upcoming": [turn_payload(self.manager, t) for t in upcoming[:UPCOMING]],
        }
