from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.chore_rota.history import due_turns, entry, prune, summarize
from custom_components.chore_rota.schedule import Turn

from .helpers import daily

TZ = ZoneInfo("Asia/Jerusalem")
TODAY = date(2027, 1, 20)


def at(day, hour, minute=0):
    return datetime(2027, 1, day, hour, minute, tzinfo=TZ)


def test_window_is_open_closed():
    found = due_turns([daily()], at(6, 7), at(7, 7))
    assert [when for when, _ in found] == [at(7, 7)]


def test_nothing_before_the_last_processed_time():
    assert due_turns([daily()], at(6, 9), at(6, 9, 1)) == []


@pytest.mark.parametrize(("day", "slot_time"), [
    (date(2027, 3, 26), "02:30"),   # spring forward skips it
    (date(2027, 10, 31), "01:30"),  # autumn repeats it
])
def test_dst_recorded_once(day, slot_time):
    item = daily(slot_time)
    moment = datetime.combine(day, time(), tzinfo=TZ).astimezone(UTC) - timedelta(hours=1)
    count, previous = 0, moment.astimezone(TZ)
    for _ in range(6 * 60):
        moment += timedelta(minutes=1)
        now = moment.astimezone(TZ)
        count += len([t for _, t in due_turns([item], previous, now) if t.date == day])
        previous = now
    assert count == 1


def turn(day, person="person.alex", swapped=False, rota=None, chore_id="c1"):
    return Turn(day, time(7), chore_id, "Walk", "am", "Morning", person, swapped, rota)


def test_entry_names_who_the_rota_had():
    got = entry(turn(TODAY, "person.sam", True, "person.alex"), "Sam", "Alex")
    assert (got["person_name"], got["swapped"], got["rota_name"]) == ("Sam", True, "Alex")
    assert got["date"] == "2027-01-20" and got["time"] == "07:00"


def test_prune_and_summarize():
    entries = [entry(turn(TODAY - timedelta(days=731)), "Alex", None),
               entry(turn(TODAY - timedelta(days=7)), "Alex", None),
               entry(turn(TODAY), "Alex", None)]
    assert len(prune(entries, TODAY)) == 2
    assert len(summarize(entries, TODAY, 7)["entries"]) == 1
    month = summarize(entries, TODAY, 30)
    assert month["counts"] == [{"name": "Alex", "turns": 2}]
    assert month["entries"][0]["date"] == "2027-01-20"  # newest first


def test_summarize_filters_and_skips_nobody_in_counts():
    entries = [entry(turn(TODAY, "", True, "person.alex"), None, "Alex"),
               entry(turn(TODAY, chore_id="c2"), "Sam", None)]
    assert summarize(entries, TODAY, 7)["counts"] == [{"name": "Sam", "turns": 1}]
    assert len(summarize(entries, TODAY, 7)["entries"]) == 2
    assert len(summarize(entries, TODAY, 7, "c1")["entries"]) == 1
