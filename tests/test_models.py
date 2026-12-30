from datetime import date, time

import pytest

from custom_components.chore_rota.models import (
    ChoreError, cell_key, chore_from_dict, chore_from_input, chore_to_dict)
from custom_components.chore_rota.schedule import turns_between

TODAY = date(2027, 1, 6)  # Wednesday
BASE = {"name": "Walk the dog", "repeat": "weekly", "weekdays": [0, 5],
        "slots": [{"id": "am", "name": "Morning", "time": "07:00"}],
        "who": {"am:0": ["person.alex"], "am:5": ["person.alex", "person.sam"]}}


def test_valid_chore_round_trips():
    chore = chore_from_input(BASE, TODAY)
    assert chore.reminders is False
    assert chore.since == {"am:0": TODAY, "am:5": TODAY}
    assert chore.overrides == {}
    assert chore_from_dict(chore_to_dict(chore)) == chore


@pytest.mark.parametrize("patch", [
    {"name": "  "}, {"weekdays": []}, {"weekdays": [7]}, {"slots": []},
    {"slots": [{"id": "am", "name": "Morning", "time": "25:00"}]},
    {"slots": [{"id": "am", "name": " ", "time": "07:00"}]},
    {"slots": [{"id": "a|m", "name": "Morning", "time": "07:00"}]},
    {"repeat": "yearly"},
    {"repeat": "once"},
    {"repeat": "once", "date": "2027-01-05"},
    {"repeat": "monthly", "month_day": 32},
    {"who": {"am:0": "person.alex"}},
])
def test_bad_input_rejected(patch):
    with pytest.raises(ChoreError):
        chore_from_input({**BASE, **patch}, TODAY)


def test_unknown_and_empty_cells_dropped():
    chore = chore_from_input({**BASE, "who": {"am:0": [], "am:3": ["person.kim"]}}, TODAY)
    assert chore.who == {}


def test_since_moves_only_for_the_changed_cell():
    first = chore_from_input(BASE, TODAY)
    who = {**BASE["who"], "am:0": ["person.kim"]}
    edited = chore_from_input({**BASE, "who": who}, date(2027, 1, 13), previous=first)
    assert edited.id == first.id
    assert edited.since == {"am:0": date(2027, 1, 13), "am:5": TODAY}


def test_changing_repeat_restarts_every_cell():
    first = chore_from_input({**BASE, "repeat": "monthly", "month_day": 1,
                              "who": {"am": ["person.alex"]}}, TODAY)
    edited = chore_from_input({**BASE, "repeat": "monthly", "month_day": 2,
                               "who": {"am": ["person.alex"]}}, date(2027, 2, 1), previous=first)
    assert edited.since == {"am": date(2027, 2, 1)}


def test_old_one_date_chore_can_still_be_renamed():
    data = {**BASE, "repeat": "once", "date": "2027-01-06", "who": {"am": ["person.alex"]}}
    first = chore_from_input(data, TODAY)
    assert chore_from_input({**data, "name": "New"}, date(2027, 1, 7), previous=first).name == "New"


def test_overrides_come_from_previous_and_follow_slots():
    first = chore_from_input({**BASE, "overrides": {"2027-01-09|am": "person.kim"}}, TODAY)
    assert first.overrides == {}
    from dataclasses import replace
    swapped = replace(first, overrides={"2027-01-09|am": "person.kim", "2027-01-09|gone": "x"})
    assert chore_from_input(BASE, TODAY, previous=swapped).overrides == {"2027-01-09|am": "person.kim"}


def test_cell_key():
    assert cell_key("weekly", "am", 5) == "am:5"
    assert cell_key("monthly", "am", None) == "am"


def test_a_slot_already_passed_today_starts_from_tomorrow():
    who = {"am:2": ["person.alex", "person.sam"]}
    data = {**BASE, "weekdays": [2], "who": who}
    late = chore_from_input(data, TODAY, now=time(9))
    early = chore_from_input(data, TODAY, now=time(6))
    assert late.since["am:2"] == date(2027, 1, 7)
    assert early.since["am:2"] == TODAY
    # The first name goes first at the next turn that really happens, and today still shows it.
    for day in (TODAY, date(2027, 1, 13)):
        assert [t.person_id for t in turns_between(late, day, day)] == ["person.alex"]


AM = BASE["slots"][0]


@pytest.mark.parametrize("patch", [
    {"name": ["x"]}, {"slots": 5}, {"slots": ["x"]}, {"weekdays": 5}, {"who": ["x"]},
    {"slots": [{**AM, "id": 5}]}, {"slots": [{**AM, "name": ["x"]}]},
])
def test_wrong_types_rejected(patch):
    with pytest.raises(ChoreError):
        chore_from_input({**BASE, **patch}, TODAY)


@pytest.mark.parametrize("patch", [
    {"name": "A" * 101},
    {"slots": [{**AM, "name": "A" * 51}]},
    {"slots": [{**AM, "id": f"s{i}"} for i in range(25)]},
    {"who": {"am:0": [f"person.p{i}" for i in range(51)]}},
])
def test_oversized_input_rejected(patch):
    with pytest.raises(ChoreError):
        chore_from_input({**BASE, **patch}, TODAY)


def test_input_at_the_size_limits_accepted():
    people = [f"person.p{i}" for i in range(50)]
    slots = [{"id": f"s{i}", "name": "B" * 50, "time": "07:00"} for i in range(24)]
    chore = chore_from_input(
        {**BASE, "name": "A" * 100, "slots": slots, "who": {"s0:0": people}}, TODAY)
    assert len(chore.slots) == 24 and len(chore.who["s0:0"]) == 50


@pytest.mark.parametrize("patch", [
    {"who": {"am:0": ["sensor.anything"]}},
    {"who": {"am:0": ["alex"]}},
    {"who": {"am:0": ["person.alex\n"]}},
    {"slots": [{**AM, "id": "am\n"}]},
    {"slots": [{**AM, "time": "07:00\n"}]},
])
def test_loose_values_rejected(patch):
    with pytest.raises(ChoreError):
        chore_from_input({**BASE, **patch}, TODAY)
