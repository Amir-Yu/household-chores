from dataclasses import replace
from datetime import date, datetime

from custom_components.chore_rota.models import chore_from_input, chore_to_dict
from custom_components.chore_rota.schedule import current_turn, occurs_on, turns_between

from .helpers import ALEX, AM, KIM, PM, SAM, chore, monthly, once, saturday


def who(item, start, end):
    return [t.person_id for t in turns_between(item, start, end)]


def test_two_people_alternate_week_by_week():
    assert who(saturday(), date(2027, 1, 9), date(2027, 1, 30)) == [ALEX, SAM, ALEX, SAM]


def test_order_does_not_depend_on_query_start():
    assert who(saturday(), date(2027, 1, 16), date(2027, 1, 16)) == [SAM]


def test_editing_one_cell_keeps_other_orders():
    first = chore(weekdays=[0, 5], who={"am:0": [ALEX], "am:5": [ALEX, SAM]})
    data = chore_to_dict(first)
    data["who"]["am:0"] = [KIM]
    edited = chore_from_input(data, date(2027, 1, 13), previous=first)
    assert who(edited, date(2027, 1, 16), date(2027, 1, 16)) == [SAM]


def test_month_end():
    assert occurs_on(monthly(31), date(2027, 2, 28))
    assert occurs_on(monthly(0), date(2028, 2, 29))
    assert not occurs_on(monthly(0), date(2027, 3, 30))


def test_monthly_turns_alternate_each_month():
    item = monthly(0, [ALEX, SAM])
    assert who(item, date(2027, 1, 1), date(2027, 3, 31)) == [ALEX, SAM, ALEX]


def test_once():
    turns = turns_between(once(date(2027, 1, 14)), date(2027, 1, 1), date(2027, 12, 31))
    assert [t.date for t in turns] == [date(2027, 1, 14)]


def test_turns_sorted_by_date_then_time():
    item = chore(slots=[PM, AM], weekdays=[2, 3], who={k: [ALEX] for k in ("am:2", "pm:2", "am:3")})
    got = [(t.date.day, t.slot_id) for t in turns_between(item, date(2027, 1, 6), date(2027, 1, 7))]
    assert got == [(6, "am"), (6, "pm"), (7, "am")]


def test_override_replaces_one_turn_only():
    item = replace(saturday(), overrides={"2027-01-09|am": KIM})
    assert who(item, date(2027, 1, 9), date(2027, 1, 23)) == [KIM, SAM, ALEX]
    first, second = turns_between(item, date(2027, 1, 9), date(2027, 1, 16))
    assert (first.swapped, first.rota_person_id) == (True, ALEX)
    assert (second.swapped, second.rota_person_id) == (False, None)


def test_override_nobody_stays_visible():
    item = replace(saturday(), overrides={"2027-01-09|am": ""})
    [turn] = turns_between(item, date(2027, 1, 9), date(2027, 1, 9))
    assert (turn.person_id, turn.rota_person_id, turn.swapped) == ("", ALEX, True)


def test_override_ignored_on_a_day_without_the_chore():
    item = replace(saturday(), overrides={"2027-01-10|am": KIM})
    assert who(item, date(2027, 1, 10), date(2027, 1, 10)) == []


def test_current_turn():
    item = chore(slots=[AM, PM], weekdays=list(range(7)),
                 who={**{f"am:{d}": [ALEX] for d in range(7)}, **{f"pm:{d}": [SAM] for d in range(7)}})
    assert current_turn(item, datetime(2027, 1, 6, 6, 0)).slot_id == "am"
    assert current_turn(item, datetime(2027, 1, 6, 15, 59)).slot_id == "am"
    assert current_turn(item, datetime(2027, 1, 6, 16, 0)).slot_id == "pm"


def test_current_turn_looks_ahead():
    assert current_turn(saturday(), datetime(2027, 1, 10, 12, 0)).date == date(2027, 1, 16)
    assert current_turn(once(date(2027, 6, 1)), datetime(2027, 1, 6)).date == date(2027, 6, 1)
    assert current_turn(once(date(2027, 1, 1)), datetime(2027, 1, 6)) is None
