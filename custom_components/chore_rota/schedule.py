"""Which days a chore happens and whose turn it is. No Home Assistant imports."""
from __future__ import annotations

from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from .models import Chore, cell_key

LOOK_AHEAD_DAYS = 62


@dataclass(frozen=True)
class Turn:
    date: date
    time: time
    chore_id: str
    chore_name: str
    slot_id: str
    slot_name: str
    person_id: str  # "" when changed to nobody
    swapped: bool = False
    rota_person_id: str | None = None  # who the rota had, only when swapped


def _month_day(chore: Chore, year: int, month: int) -> int:
    last = monthrange(year, month)[1]
    return last if chore.month_day == 0 else min(chore.month_day, last)


def occurs_on(chore: Chore, day: date) -> bool:
    if chore.repeat == "once":
        return day == chore.date
    if chore.repeat == "weekly":
        return day.weekday() in chore.weekdays
    return day.day == _month_day(chore, day.year, day.month)


def _turn_index(chore: Chore, since: date, day: date) -> int:
    """Occurrences between the cell's first one on or after `since` and `day`."""
    if chore.repeat == "weekly":
        first = since + timedelta(days=(day.weekday() - since.weekday()) % 7)
        return (day - first).days // 7
    if chore.repeat == "monthly":
        passed = since.day > _month_day(chore, since.year, since.month)
        return (day.year - since.year) * 12 + day.month - since.month - passed
    return 0


def _rota(chore: Chore, slot_id: str, day: date) -> str:
    key = cell_key(chore.repeat, slot_id, day.weekday())
    people = chore.who.get(key)
    if not people:
        return ""
    return people[max(0, _turn_index(chore, chore.since[key], day)) % len(people)]


def _turns_on(chore: Chore, day: date) -> list[Turn]:
    if not occurs_on(chore, day):
        return []
    turns = []
    for slot in chore.slots:
        rota = _rota(chore, slot.id, day)
        override = chore.overrides.get(f"{day.isoformat()}|{slot.id}")
        swapped = override is not None and override != rota
        person = override if swapped else rota
        if person or swapped:
            turns.append(Turn(day, slot.time, chore.id, chore.name, slot.id, slot.name,
                              person, swapped, rota if swapped else None))
    return turns


def turns_between(chore: Chore, start: date, end: date) -> list[Turn]:
    return [turn for offset in range((end - start).days + 1)
            for turn in _turns_on(chore, start + timedelta(days=offset))]


def current_turn(chore: Chore, now: datetime) -> Turn | None:
    """Latest of today's turns that has started, else today's first, else the next one."""
    today = now.date()
    todays = _turns_on(chore, today)
    if todays:
        started = [t for t in todays if t.time <= now.time()]
        return started[-1] if started else todays[0]
    if chore.repeat == "once":
        return next(iter(_turns_on(chore, chore.date)), None) if chore.date > today else None
    upcoming = turns_between(chore, today + timedelta(days=1), today + timedelta(days=LOOK_AHEAD_DAYS))
    return upcoming[0] if upcoming else None
