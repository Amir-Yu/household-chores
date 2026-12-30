"""Turns as the page, card and sensors see them."""
from __future__ import annotations

from .manager import ChoreManager
from .schedule import Turn


def turn_payload(manager: ChoreManager, turn: Turn) -> dict:
    return {
        "date": turn.date.isoformat(), "time": turn.time.strftime("%H:%M"),
        "chore_id": turn.chore_id, "chore_name": turn.chore_name,
        "slot_id": turn.slot_id, "slot_name": turn.slot_name,
        "person_id": turn.person_id, "person_name": manager.person_name(turn.person_id),
        "swapped": turn.swapped,
    }
