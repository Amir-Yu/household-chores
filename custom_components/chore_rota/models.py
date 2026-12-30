"""Chore model and input validation. No Home Assistant imports."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, time, timedelta
import re
from uuid import uuid4

REPEATS = ("once", "weekly", "monthly")
MAX_NAME = 100
MAX_SLOT_NAME = 50
MAX_SLOTS = 24
MAX_PEOPLE = 50
_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
_PERSON = re.compile(r"person\.[a-z0-9_]+")
_TIME = re.compile(r"([01][0-9]|2[0-3]):([0-5][0-9])")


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


def _typed(value: object, kind: type, message: str):
    """A missing value becomes an empty one. Anything of another type is rejected."""
    if value is None:
        return kind()
    if not isinstance(value, kind):
        raise ChoreError(message)
    return value


def _name(value: object, limit: int, missing: str) -> str:
    name = _typed(value, str, missing).strip()
    if not name:
        raise ChoreError(missing)
    if len(name) > limit:
        raise ChoreError(f"Keep names to {limit} characters or fewer.")
    return name


def _slot(data: object) -> Slot:
    data = _typed(data, dict, "Invalid time of day.")
    slot_id = _typed(data.get("id"), str, "Invalid time of day.") or uuid4().hex
    if not _ID.fullmatch(slot_id):
        raise ChoreError("Invalid time of day.")
    name = _name(data.get("name"), MAX_SLOT_NAME, "Give every time of day a name.")
    match = _TIME.fullmatch(str(data.get("time") or ""))
    if not match:
        raise ChoreError("Give every time of day a time.")
    return Slot(slot_id, name, time(int(match[1]), int(match[2])))


def chore_from_input(
    data: dict, today: date, previous: Chore | None = None, now: time | None = None
) -> Chore:
    name = _name(data.get("name"), MAX_NAME, "Give the chore a name.")
    repeat = data.get("repeat")
    if repeat not in REPEATS:
        raise ChoreError("Choose when the chore happens.")

    once_date, weekdays, month_day = None, (), None
    if repeat == "once":
        once_date = _date(data.get("date"))
        if once_date < today and (previous is None or previous.date != once_date):
            raise ChoreError("The date has already passed.")
    elif repeat == "weekly":
        chosen = _typed(data.get("weekdays"), list, "Invalid weekday.")
        weekdays = tuple(sorted({_int(d, 0, 6, "Invalid weekday.") for d in chosen}))
        if not weekdays:
            raise ChoreError("Choose at least one weekday.")
    else:
        month_day = _int(data.get("month_day"), 0, 31, "Choose a day of the month.")

    raw_slots = _typed(data.get("slots"), list, "Invalid time of day.")
    if len(raw_slots) > MAX_SLOTS:
        raise ChoreError(f"Use {MAX_SLOTS} times of day or fewer.")
    slots = tuple(sorted((_slot(s) for s in raw_slots), key=lambda s: s.time))
    if not slots:
        raise ChoreError("Add at least one time of day.")
    if len({s.id for s in slots}) != len(slots):
        raise ChoreError("Invalid time of day.")

    valid = {cell_key(repeat, s.id, d) for s in slots for d in (weekdays or (None,))}
    who: dict[str, tuple[str, ...]] = {}
    for key, people in _typed(data.get("who"), dict, "Invalid list of people.").items():
        # The format only: a person who was removed from Home Assistant stays in the rota.
        if (not isinstance(people, (list, tuple)) or len(people) > MAX_PEOPLE
                or not all(isinstance(p, str) and _PERSON.fullmatch(p) for p in people)):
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
