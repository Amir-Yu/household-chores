"""Recording and counting turns. No Home Assistant imports."""
from __future__ import annotations

from collections import Counter
from datetime import UTC, date, datetime, timedelta

from .models import Chore
from .schedule import Turn, turns_between

KEEP_DAYS = 730


def due_turns(chores: list[Chore], after: datetime, until: datetime) -> list[tuple[datetime, Turn]]:
    """Turns with after < when <= until. `until` carries the local time zone."""
    zone = until.tzinfo
    low, high = after.astimezone(UTC), until.astimezone(UTC)
    start, end = after.astimezone(zone).date() - timedelta(days=1), until.date() + timedelta(days=1)
    found = []
    for chore in chores:
        for turn in turns_between(chore, start, end):
            # Comparing in UTC gives each turn one instant, also on daylight-saving days.
            instant = datetime.combine(turn.date, turn.time, tzinfo=zone).astimezone(UTC)
            if low < instant <= high:
                found.append((instant.astimezone(zone), turn))
    return sorted(found, key=lambda item: item[0].astimezone(UTC))


def entry(turn: Turn, person_name: str | None, rota_name: str | None) -> dict:
    return {
        "date": turn.date.isoformat(), "time": turn.time.strftime("%H:%M"),
        "chore_id": turn.chore_id, "chore_name": turn.chore_name,
        "slot_id": turn.slot_id, "slot_name": turn.slot_name,
        "person_id": turn.person_id, "person_name": person_name,
        "swapped": turn.swapped, "rota_name": rota_name,
    }


def prune(entries: list[dict], today: date, days: int = KEEP_DAYS) -> list[dict]:
    oldest = (today - timedelta(days=days - 1)).isoformat()
    return [e for e in entries if e["date"] >= oldest]


def summarize(entries: list[dict], today: date, days: int, chore_id: str | None = None) -> dict:
    selected = [e for e in prune(entries, today, days) if chore_id in (None, e["chore_id"])]
    selected.sort(key=lambda e: (e["date"], e["time"]), reverse=True)
    counts = Counter(e["person_name"] for e in selected if e["person_id"])
    return {"entries": selected,
            "counts": [{"name": name, "turns": n} for name, n in counts.most_common()]}
