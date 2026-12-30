from pathlib import Path

import pytest
from homeassistant.helpers import device_registry as dr
from PIL import Image

from .conftest import chore_data


@pytest.fixture
async def ws(hass, setup, hass_ws_client):
    client = await hass_ws_client(hass)

    async def call(kind, **data):
        await client.send_json_auto_id({"type": f"chore_rota/{kind}", **data})
        return await client.receive_json()

    call.client = client
    return call


def two_slots():
    return chore_data(
        slots=[{"id": "am", "name": "Morning", "time": "07:00"},
               {"id": "pm", "name": "Afternoon", "time": "16:00"}],
        who={**{f"am:{d}": ["person.alex"] for d in range(7)},
             **{f"pm:{d}": ["person.sam"] for d in range(7)}})


async def test_sensor_follows_the_clock(hass, manager, tick):
    await manager.async_save(two_slots())
    await hass.async_block_till_done()
    state = hass.states.get("sensor.walk_the_dog")
    assert state.state == "Alex" and state.attributes["slot"] == "Morning"
    assert [t["person_name"] for t in state.attributes["upcoming"]][:2] == ["Alex", "Sam"]
    assert len(state.attributes["upcoming"]) == 5
    await tick("16:00")
    assert hass.states.get("sensor.walk_the_dog").state == "Sam"


async def test_sensor_nobody_and_no_turn(hass, manager):
    await manager.async_save(chore_data(who={}))
    await manager.async_save(chore_data("Recycling"))
    hass.states.async_remove("person.alex")
    await manager.async_save(chore_data("Dishes"))
    await hass.async_block_till_done()
    assert hass.states.get("sensor.walk_the_dog").state == "unknown"
    assert hass.states.get("sensor.dishes").state == "nobody"


async def test_sensor_removed_with_chore(hass, manager):
    chore = await manager.async_save(chore_data())
    await hass.async_block_till_done()
    await manager.async_delete(chore.id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.walk_the_dog") is None


async def test_save_then_config_and_turns(ws):
    saved = await ws("save", chore=chore_data())
    assert saved["success"]
    config = (await ws("config"))["result"]
    assert config["today"] == "2027-01-06" and config["is_admin"] is True
    assert config["chores"][0]["id"] == saved["result"]["chore"]["id"]
    assert {p["name"] for p in config["people"]} == {"Alex", "Sam", "Kim"}
    turns = (await ws("turns", start="2027-01-06", end="2027-01-07"))["result"]["turns"]
    assert [(t["date"], t["time"], t["person_name"], t["swapped"]) for t in turns] == [
        ("2027-01-06", "07:00", "Alex", False), ("2027-01-07", "07:00", "Alex", False)]


async def test_set_turn_history_and_delete(ws, tick):
    chore_id = (await ws("save", chore=chore_data()))["result"]["chore"]["id"]
    assert (await ws("set_turn", chore_id=chore_id, date="2027-01-06", slot_id="am",
                     person_id="person.sam"))["success"]
    await tick("07:00")
    history = (await ws("history", days=7))["result"]
    assert history["counts"] == [{"name": "Sam", "turns": 1}]
    assert history["entries"][0]["rota_name"] == "Alex"
    assert (await ws("delete", chore_id=chore_id))["success"]


@pytest.mark.parametrize(("kind", "data"), [
    ("save", {"chore": {}}),
    ("delete", {"chore_id": "x"}),
    ("set_turn", {"chore_id": "x", "date": "2027-01-06", "slot_id": "am", "person_id": None}),
    ("set_notify", {"person_id": "person.alex", "enabled": False}),
])
async def test_non_admin_can_read_not_write(hass, setup, hass_ws_client, hass_read_only_access_token,
                                            kind, data):
    client = await hass_ws_client(hass, hass_read_only_access_token)
    await client.send_json_auto_id({"type": f"chore_rota/{kind}", **data})
    assert (await client.receive_json())["error"]["code"] == "unauthorized"
    await client.send_json_auto_id({"type": "chore_rota/config"})
    assert (await client.receive_json())["result"]["is_admin"] is False


async def test_set_notify(ws):
    assert (await ws("set_notify", person_id="person.alex", enabled=False))["success"]
    people = (await ws("config"))["result"]["people"]
    assert [p["name"] for p in people if not p["notify"]] == ["Alex"]


async def test_invalid_chore_not_saved(ws, manager):
    reply = await ws("save", chore=chore_data(name=" "))
    assert reply["error"] == {"code": "invalid_chore", "message": "Give the chore a name."}
    assert manager.chores == {}


@pytest.mark.parametrize("end", ["2027-04-01", "2027-01-05"])
async def test_range_limit(ws, end):
    assert (await ws("turns", start="2027-01-06", end=end))["error"]["code"] == "invalid_range"


async def test_subscribe_fires_on_save(ws, manager):
    assert (await ws("subscribe"))["success"]
    await manager.async_save(chore_data())
    assert (await ws.client.receive_json(timeout=5))["type"] == "event"


async def test_panel_and_files_served(hass, setup, hass_client):
    panel = hass.data["frontend_panels"]["chore-rota"]
    assert panel.require_admin is False and panel.sidebar_title == "Chores"
    client = await hass_client()
    response = await client.get("/chore_rota_static/panel.js")
    assert response.status == 200
    assert await hass.config_entries.async_unload(setup.entry_id)
    assert "chore-rota" not in hass.data["frontend_panels"]


async def test_card_module_loaded(hass, setup, hass_client):
    urls = hass.data["frontend_extra_module_url"].urls
    assert any(u.startswith("/chore_rota_static/card.js") for u in urls)
    client = await hass_client()
    assert (await client.get("/chore_rota_static/card.js")).status == 200


async def test_open_pages_keep_updating_after_a_reload(hass, ws, setup):
    assert (await ws("subscribe"))["success"]
    assert await hass.config_entries.async_reload(setup.entry_id)
    assert (await ws.client.receive_json(timeout=5))["type"] == "event"  # told to re-read on load
    await setup.runtime_data.async_save(chore_data())
    assert (await ws.client.receive_json(timeout=5))["type"] == "event"


async def test_integration_page_opens_the_chores_page(hass, setup):
    [device] = dr.async_entries_for_config_entry(dr.async_get(hass), setup.entry_id)
    assert device.configuration_url == "homeassistant://chore-rota"
    assert device.name == "Household Chores"


def test_has_its_own_icon():
    brand = Path(__file__).parents[1] / "custom_components" / "chore_rota" / "brand"
    for name, size in (("icon.png", 256), ("icon@2x.png", 512)):
        with Image.open(brand / name) as image:
            assert image.size == (size, size)
