from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.chore_rota.const import DOMAIN

TZ = ZoneInfo("Asia/Jerusalem")


@pytest.fixture(autouse=True)
def auto_enable(request):
    if "hass" in request.fixturenames:
        request.getfixturevalue("enable_custom_integrations")


def add_person(hass, key, name, phone=True):
    trackers = []
    if phone:
        entry = MockConfigEntry(domain="mobile_app", data={"device_name": f"{name} Phone"})
        entry.add_to_hass(hass)
        trackers = [er.async_get(hass).async_get_or_create(
            "device_tracker", "mobile_app", key, config_entry=entry,
            suggested_object_id=f"{key}_phone").entity_id]
    hass.states.async_set(f"person.{key}", "home",
                          {"friendly_name": name, "device_trackers": trackers})


@pytest.fixture
def clock(freezer):
    """Move the clock: clock("07:00") or clock("07:00", day=7)."""
    def move(hhmm, day=6):
        hour, minute = map(int, hhmm.split(":"))
        freezer.move_to(datetime(2027, 1, day, hour, minute, tzinfo=TZ))
    return move


@pytest.fixture
async def setup(hass, clock):
    await hass.config.async_set_time_zone("Asia/Jerusalem")
    clock("06:00")
    add_person(hass, "alex", "Alex")
    add_person(hass, "sam", "Sam")
    add_person(hass, "kim", "Kim", phone=False)
    entry = MockConfigEntry(domain=DOMAIN, title="Household Chores")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.fixture
def manager(setup):
    return setup.runtime_data


@pytest.fixture
def tick(hass, clock, manager):
    async def run(hhmm, day=6):
        clock(hhmm, day)
        await manager.async_tick(dt_util.now())
        await hass.async_block_till_done()
    return run


def chore_data(name="Walk the dog", person="person.alex", time="07:00", reminders=True, **extra):
    return {"name": name, "repeat": "weekly", "weekdays": list(range(7)),
            "slots": [{"id": "am", "name": "Morning", "time": time}],
            "who": {f"am:{d}": [person] for d in range(7)}, "reminders": reminders, **extra}
