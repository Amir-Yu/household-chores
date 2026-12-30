"""Commands used by the Chores page and the dashboard card."""
from __future__ import annotations

from functools import wraps

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.util import dt as dt_util

from .const import DOMAIN, SIGNAL_CHANGED
from .history import summarize
from .models import ChoreError, chore_to_dict
from .payload import turn_payload
from .schedule import LOOK_AHEAD_DAYS, turns_between


def with_manager(func):
    """Pass the loaded manager in, and report input errors to the page."""
    @wraps(func)
    async def wrapper(hass, connection, msg):
        entries = hass.config_entries.async_loaded_entries(DOMAIN)
        if not entries:
            connection.send_error(msg["id"], "not_loaded", "Household Chores is not set up.")
            return
        try:
            await func(hass, connection, msg, entries[0].runtime_data)
        except ChoreError as err:
            connection.send_error(msg["id"], "invalid_chore", str(err))

    return wrapper


def command(name: str, schema: dict | None = None):
    return websocket_api.websocket_command(
        {vol.Required("type"): f"{DOMAIN}/{name}", **(schema or {})})


@command("config")
@websocket_api.async_response
@with_manager
async def ws_config(hass, connection, msg, manager):
    connection.send_result(msg["id"], {
        "chores": [chore_to_dict(c) for c in manager.chores.values()],
        "people": manager.people(),
        "today": dt_util.now().date().isoformat(),
        "is_admin": connection.user.is_admin,
    })


@command("turns", {vol.Required("start"): cv.date, vol.Required("end"): cv.date})
@websocket_api.async_response
@with_manager
async def ws_turns(hass, connection, msg, manager):
    if not 0 <= (msg["end"] - msg["start"]).days <= LOOK_AHEAD_DAYS:
        connection.send_error(msg["id"], "invalid_range", "Invalid date range.")
        return
    turns = [t for c in manager.chores.values() for t in turns_between(c, msg["start"], msg["end"])]
    turns.sort(key=lambda t: (t.date, t.time, t.chore_name.casefold()))
    connection.send_result(msg["id"], {
        "turns": [turn_payload(manager, t) for t in turns],
        "today": dt_util.now().date().isoformat(),
    })


@command("history", {vol.Required("days"): vol.In([7, 30, 365]), vol.Optional("chore_id"): str})
@websocket_api.async_response
@with_manager
async def ws_history(hass, connection, msg, manager):
    connection.send_result(msg["id"], summarize(
        manager.history, dt_util.now().date(), msg["days"], msg.get("chore_id")))


@command("save", {vol.Required("chore"): dict})
@websocket_api.require_admin
@websocket_api.async_response
@with_manager
async def ws_save(hass, connection, msg, manager):
    chore = await manager.async_save(msg["chore"])
    connection.send_result(msg["id"], {"chore": chore_to_dict(chore)})


@command("delete", {vol.Required("chore_id"): str})
@websocket_api.require_admin
@websocket_api.async_response
@with_manager
async def ws_delete(hass, connection, msg, manager):
    await manager.async_delete(msg["chore_id"])
    connection.send_result(msg["id"], {})


@command("set_turn", {
    vol.Required("chore_id"): str, vol.Required("date"): cv.date,
    vol.Required("slot_id"): str, vol.Required("person_id"): vol.Any(str, None),
})
@websocket_api.require_admin
@websocket_api.async_response
@with_manager
async def ws_set_turn(hass, connection, msg, manager):
    await manager.async_set_turn(msg["chore_id"], msg["date"], msg["slot_id"], msg["person_id"])
    connection.send_result(msg["id"], {})


@command("set_notify", {vol.Required("person_id"): str, vol.Required("enabled"): bool})
@websocket_api.require_admin
@websocket_api.async_response
@with_manager
async def ws_set_notify(hass, connection, msg, manager):
    await manager.async_set_notify(msg["person_id"], msg["enabled"])
    connection.send_result(msg["id"], {})


@command("subscribe")
@callback
def ws_subscribe(hass, connection, msg):
    @callback
    def changed() -> None:
        connection.send_message(websocket_api.event_message(msg["id"], {}))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_CHANGED, changed)
    connection.send_result(msg["id"])


@callback
def async_register(hass: HomeAssistant) -> None:
    for handler in (ws_config, ws_turns, ws_history, ws_save, ws_delete, ws_set_turn, ws_set_notify,
                    ws_subscribe):
        websocket_api.async_register_command(hass, handler)
