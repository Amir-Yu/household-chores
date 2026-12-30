from datetime import date

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_mock_service

from custom_components.chore_rota.const import DOMAIN
from custom_components.chore_rota.models import ChoreError

from .conftest import chore_data

TODAY = date(2027, 1, 6)


def phone(hass, key):
    return async_mock_service(hass, "notify", f"mobile_app_{key}_phone")


async def test_reminder_sent_and_recorded(hass, manager, tick):
    calls = phone(hass, "alex")
    await manager.async_save(chore_data())
    await tick("07:00")
    assert calls[0].data == {"title": "Walk the dog", "message": "Morning: your turn"}
    assert manager.history[0]["person_name"] == "Alex"


async def test_no_reminder_when_off(hass, manager, tick):
    calls = phone(hass, "alex")
    await manager.async_save(chore_data(reminders=False))
    await tick("07:00")
    assert calls == [] and len(manager.history) == 1


async def test_missed_reminder_not_sent_but_recorded(hass, manager, tick):
    calls = phone(hass, "alex")
    await manager.async_save(chore_data())
    await tick("09:00")
    assert calls == [] and len(manager.history) == 1


async def test_saving_after_slot_time_records_nothing(hass, manager, tick, clock):
    calls = phone(hass, "alex")
    clock("09:00")
    await manager.async_save(chore_data())
    await tick("09:01")
    assert manager.history == [] and calls == []


async def test_edit_records_old_rota_first(hass, manager, clock):
    saved = await manager.async_save(chore_data())
    clock("09:00")
    await manager.async_save(chore_data(person="person.sam", id=saved.id))
    assert [e["person_name"] for e in manager.history] == ["Alex"]


async def test_one_failing_phone_does_not_stop_others(hass, manager, tick):
    async def broken(call: ServiceCall):
        raise HomeAssistantError("offline")

    hass.services.async_register("notify", "mobile_app_alex_phone", broken)
    calls = phone(hass, "sam")
    await manager.async_save(chore_data())
    await manager.async_save(chore_data("Recycling", "person.sam"))
    await tick("07:00")
    assert len(calls) == 1 and len(manager.history) == 2


async def test_person_without_phone(hass, manager, tick):
    phone(hass, "alex")
    await manager.async_save(chore_data(person="person.kim"))
    await tick("07:00")
    people = {p["id"]: p for p in manager.people()}
    assert people["person.kim"]["has_phone"] is False
    assert people["person.alex"]["has_phone"] is True
    assert len(manager.history) == 1


async def test_removed_person_recorded_as_none(hass, manager, tick):
    await manager.async_save(chore_data())
    hass.states.async_remove("person.alex")
    await tick("07:00")
    assert manager.history[0]["person_name"] is None


async def test_past_one_date_chore_removed_next_day(hass, manager, tick):
    await manager.async_save(chore_data(repeat="once", date="2027-01-06",
                                        who={"am": ["person.alex"]}))
    await tick("07:00")
    assert len(manager.chores) == 1
    await tick("00:00", day=7)
    assert manager.chores == {} and len(manager.history) == 1


async def test_swapped_turn_gets_reminder_and_history(hass, manager, tick):
    alex, sam = phone(hass, "alex"), phone(hass, "sam")
    chore = await manager.async_save(chore_data())
    await manager.async_set_turn(chore.id, TODAY, "am", "person.sam")
    await tick("07:00")
    assert alex == [] and len(sam) == 1
    entry = manager.history[0]
    assert (entry["person_name"], entry["swapped"], entry["rota_name"]) == ("Sam", True, "Alex")


async def test_back_to_rota(manager):
    chore = await manager.async_save(chore_data())
    await manager.async_set_turn(chore.id, TODAY, "am", "")
    await manager.async_set_turn(chore.id, TODAY, "am", None)
    assert manager.chores[chore.id].overrides == {}


@pytest.mark.parametrize(("day", "slot", "person"), [
    (date(2027, 1, 5), "am", "person.sam"),
    (TODAY, "pm", "person.sam"),
    (TODAY, "am", "person.nobody_here"),
])
async def test_bad_turn_change_rejected(manager, day, slot, person):
    chore = await manager.async_save(chore_data())
    with pytest.raises(ChoreError):
        await manager.async_set_turn(chore.id, day, slot, person)


async def test_passed_turn_cannot_be_changed(manager, clock):
    chore = await manager.async_save(chore_data())
    clock("07:00")
    with pytest.raises(ChoreError):
        await manager.async_set_turn(chore.id, TODAY, "am", "person.sam")


async def test_unknown_chore_rejected(manager):
    with pytest.raises(ChoreError):
        await manager.async_save(chore_data(id="nope"))
    with pytest.raises(ChoreError):
        await manager.async_delete("nope")


async def test_survives_reload(hass, setup, manager, tick):
    chore = await manager.async_save(chore_data())
    await manager.async_set_turn(chore.id, date(2027, 1, 7), "am", "person.sam")
    await tick("07:00")
    before = (dict(manager.chores), list(manager.history))
    assert await hass.config_entries.async_reload(setup.entry_id)
    await hass.async_block_till_done()
    assert (setup.runtime_data.chores, setup.runtime_data.history) == before


async def test_single_instance(hass, setup):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] == "abort"


async def test_first_name_goes_first_when_saved_after_the_time(manager, clock):
    clock("09:00")
    who = {f"am:{d}": ["person.alex", "person.sam"] for d in range(7)}
    await manager.async_save(chore_data(who=who))
    clock("07:00", day=13)
    await manager.async_tick(dt_util.now())
    assert manager.history[-1]["person_name"] == "Alex"


async def test_moving_a_recorded_slot_later_does_not_record_it_again(hass, manager, tick, clock):
    calls = phone(hass, "alex")
    chore = await manager.async_save(chore_data())
    await tick("07:00")
    clock("08:00")
    slots = [{"id": "am", "name": "Morning", "time": "09:00"}]
    await manager.async_save(chore_data(id=chore.id, slots=slots))
    with pytest.raises(ChoreError):
        await manager.async_set_turn(chore.id, TODAY, "am", "person.sam")
    await tick("09:00")
    assert len(manager.history) == 1 and len(calls) == 1


async def test_rejected_edit_does_not_drop_a_due_reminder(hass, manager, clock):
    calls = phone(hass, "alex")
    await manager.async_save(chore_data())
    clock("07:00")  # the turn is due, but the minute tick has not run yet
    with pytest.raises(ChoreError):
        await manager.async_save(chore_data(id="nope"))
    await hass.async_block_till_done()
    assert len(calls) == 1 and len(manager.history) == 1


@pytest.mark.parametrize("chore_id", [["x"], 5])
async def test_wrong_type_of_chore_id_rejected(manager, chore_id):
    with pytest.raises(ChoreError):
        await manager.async_save(chore_data(id=chore_id))


async def test_removing_the_integration_deletes_its_data(hass, hass_storage, setup, manager):
    await manager.async_save(chore_data())
    assert DOMAIN in hass_storage
    await hass.config_entries.async_remove(setup.entry_id)
    await hass.async_block_till_done()
    assert DOMAIN not in hass_storage


async def test_muted_person_gets_no_reminder(hass, manager, tick):
    alex, sam = phone(hass, "alex"), phone(hass, "sam")
    await manager.async_set_notify("person.alex", False)
    await manager.async_save(chore_data())
    await manager.async_save(chore_data("Recycling", "person.sam"))
    await tick("07:00")
    assert alex == [] and len(sam) == 1 and len(manager.history) == 2


async def test_notify_choice_survives_reload_and_can_be_undone(hass, setup, manager):
    await manager.async_set_notify("person.alex", False)
    assert await hass.config_entries.async_reload(setup.entry_id)
    await hass.async_block_till_done()
    people = {p["id"]: p["notify"] for p in setup.runtime_data.people()}
    assert people == {"person.alex": False, "person.sam": True, "person.kim": True}
    await setup.runtime_data.async_set_notify("person.alex", True)
    assert all(p["notify"] for p in setup.runtime_data.people())


async def test_notify_choice_for_unknown_person_rejected(manager):
    with pytest.raises(ChoreError):
        await manager.async_set_notify("person.nobody_here", False)
