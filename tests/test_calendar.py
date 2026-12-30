from datetime import datetime

from homeassistant.helpers import entity_registry as er

from custom_components.chore_rota.const import DOMAIN

from .conftest import TZ, chore_data

CALENDAR = "calendar.household_chores"


async def events(hass, first=6, last=8):
    reply = await hass.services.async_call(
        "calendar", "get_events",
        {"entity_id": CALENDAR,
         "start_date_time": datetime(2027, 1, first, tzinfo=TZ).isoformat(),
         "end_date_time": datetime(2027, 1, last, tzinfo=TZ).isoformat()},
        blocking=True, return_response=True)
    return [(e["start"][:16], e["end"][11:16], e["summary"], e.get("description"))
            for e in reply[CALENDAR]["events"]]


async def test_turns_appear_as_events(hass, manager):
    await manager.async_save(chore_data())
    assert await events(hass) == [
        ("2027-01-06T07:00", "07:30", "Walk the dog: Alex", "Morning"),
        ("2027-01-07T07:00", "07:30", "Walk the dog: Alex", "Morning")]


async def test_events_follow_a_changed_turn(hass, manager):
    chore = await manager.async_save(chore_data())
    await manager.async_set_turn(chore.id, datetime(2027, 1, 7).date(), "am", "person.sam")
    await manager.async_set_turn(chore.id, datetime(2027, 1, 6).date(), "am", "")
    assert [e[2] for e in await events(hass)] == ["Walk the dog: Sam"]


async def test_past_events_come_from_history(hass, manager, tick, clock):
    chore = await manager.async_save(chore_data())
    assert await events(hass, 4, 6) == []  # nothing is invented before the chore existed
    await tick("07:00")
    clock("09:00")
    await manager.async_save(chore_data(person="person.sam", id=chore.id))
    assert [e[2] for e in await events(hass)] == ["Walk the dog: Alex", "Walk the dog: Sam"]
    await manager.async_delete(chore.id)
    assert [e[2] for e in await events(hass)] == ["Walk the dog: Alex"]


async def test_calendar_state_shows_the_next_turn(hass, manager):
    await manager.async_save(chore_data())
    await hass.async_block_till_done()
    state = hass.states.get(CALENDAR)
    assert state.state == "off" and state.attributes["message"] == "Walk the dog: Alex"


async def test_calendar_stays_when_chores_change(hass, manager):
    chore = await manager.async_save(chore_data())
    await manager.async_delete(chore.id)
    await hass.async_block_till_done()
    assert er.async_get(hass).async_get(CALENDAR).platform == DOMAIN
    assert hass.states.get(CALENDAR).state == "off"
