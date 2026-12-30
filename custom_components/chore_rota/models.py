"""Chore model and input validation. No Home Assistant imports."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, time, timedelta
import re
from uuid import uuid4

REPEATS = ("once", "weekly", "monthly")
_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class ChoreError(ValueError):
    """Input that cannot be saved. The message is shown to the user."""


@dataclass(frozen=True)
class Slot:
    id: str
    name: str
    time: time


@dataclass(frozen=True)
class Chore:
    id: str
    name: str
    repeat: str
    date: date | None
    weekdays: tuple[int, ...]
    month_day: int | None
    slots: tuple[Slot, ...]
    who: dict[str, tuple[str, ...]]
    since: dict[str, date]
    reminders: bool = False
    overrides: dict[str, str] = field(default_factory=dict)


def cell_key(chore_repeat: str, slot_id: str, weekday: int | None) -> str:
    return f"{slot_id}:{weekday}" if chore_repeat == "weekly" else slot_id


def _int(value: object, low: int, high: int, message: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
        raise ChoreError(message)
    return value


def _date(value: object) -> date:
    try:
        return date.fromisoformat(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise ChoreError("Pick a date.") from None


def _slot(data: dict) -> Slot:
    slot_id = data.get("id") or uuid4().hex
    if not _ID.match(str(slot_id)):
        raise ChoreError("Invalid time of day.")
    name = str(data.get("name") or "").strip()
    if not name:
        raise ChoreError("Give every time of day a name.")
    match = re.match(r"^([01]\d|2[0-3]):([0-5]\d)$", str(data.get("time") or ""))
    if not match:
        raise ChoreError("Give every time of day a time.")
    return Slot(str(slot_id), name, time(int(match[1]), int(match[2])))


def chore_from_input(
    data: dict, today: date, previous: Chore | None = None, now: time | None = None
) -> Chore:
    name = str(data.get("name") or "").strip()
    if not name:
        raise ChoreError("Give the chore a name.")
    repeat = data.get("repeat")
    if repeat not in REPEATS:
        raise ChoreError("Choose when the chore happens.")

    once_date, weekdays, month_day = None, (), None
    if repeat == "once":
        once_date = _date(data.get("date"))
        if once_date < today and (previous is None or previous.date != once_date):
            raise ChoreError("The date has already passed.")
    elif repeat == "weekly":
        weekdays = tuple(sorted({_int(d, 0, 6, "Invalid weekday.") for d in data.get("weekdays") or []}))
        if not weekdays:
            raise ChoreError("Choose at least one weekday.")
    else:
        month_day = _int(data.get("month_day"), 0, 31, "Choose a day of the month.")

    slots = tuple(sorted((_slot(s) for s in data.get("slots") or []), key=lambda s: s.time))
    if not slots:
        raise ChoreError("Add at least one time of day.")
    if len({s.id for s in slots}) != len(slots):
        raise ChoreError("Invalid time of day.")

    valid = {cell_key(repeat, s.id, d) for s in slots for d in (weekdays or (None,))}
    who: dict[str, tuple[str, ...]] = {}
    for key, people in (data.get("who") or {}).items():
        if not isinstance(people, (list, tuple)) or not all(isinstance(p, str) for p in people):
            raise ChoreError("Invalid list of people.")
        if key in valid and people:
            who[key] = tuple(dict.fromkeys(people))

    same_timing = previous is not None and (previous.repeat, previous.date, previous.month_day) == (
        repeat, once_date, month_day)
    # A turn whose time has passed today must not use up the first name's place.
    passed = {s.id for s in slots if now is not None and s.time <= now}
    since = {
        key: previous.since[key] if same_timing and previous.who.get(key) == people
        else today + timedelta(days=key.split(":")[0] in passed)
        for key, people in who.items()
    }
    slot_ids = {s.id for s in slots}
    overrides = {
        key: person for key, person in (previous.overrides if previous else {}).items()
        if key.split("|")[1] in slot_ids
    }
    return Chore(
        id=previous.id if previous else uuid4().hex, name=name, repeat=repeat, date=once_date,
        weekdays=weekdays, month_day=month_day, slots=slots, who=who, since=since,
        reminders=bool(data.get("reminders")), overrides=overrides)


def chore_to_dict(chore: Chore) -> dict:
    return {
        "id": chore.id, "name": chore.name, "repeat": chore.repeat,
        "date": chore.date.isoformat() if chore.date else None,
        "weekdays": list(chore.weekdays), "month_day": chore.month_day,
        "slots": [{"id": s.id, "name": s.name, "time": s.time.strftime("%H:%M")} for s in chore.slots],
        "who": {k: list(v) for k, v in chore.who.items()},
        "since": {k: v.isoformat() for k, v in chore.since.items()},
        "reminders": chore.reminders, "overrides": dict(chore.overrides),
    }


def chore_from_dict(data: dict) -> Chore:
    return Chore(
        id=data["id"], name=data["name"], repeat=data["repeat"],
        date=date.fromisoformat(data["date"]) if data["date"] else None,
        weekdays=tuple(data["weekdays"]), month_day=data["month_day"],
        slots=tuple(Slot(s["id"], s["name"], time.fromisoformat(s["time"])) for s in data["slots"]),
        who={k: tuple(v) for k, v in data["who"].items()},
        since={k: date.fromisoformat(v) for k, v in data["since"].items()},
        reminders=data["reminders"], overrides=dict(data.get("overrides", {})))
