from datetime import date

from custom_components.chore_rota.models import chore_from_input

ALEX, SAM, KIM = "person.alex", "person.sam", "person.kim"
SINCE = date(2027, 1, 6)  # Wednesday
AM = {"id": "am", "name": "Morning", "time": "07:00"}
PM = {"id": "pm", "name": "Afternoon", "time": "16:00"}


def chore(repeat="weekly", slots=(AM,), who=None, since=SINCE, name="Walk the dog", **extra):
    return chore_from_input(
        {"name": name, "repeat": repeat, "slots": list(slots), "who": who or {}, **extra}, since)


def saturday():
    return chore(weekdays=[5], who={"am:5": [ALEX, SAM]})


def daily(time="07:00", name="Walk the dog", **extra):
    slot = {"id": "am", "name": "Morning", "time": time}
    return chore(slots=[slot], weekdays=list(range(7)), name=name,
                 who={f"am:{d}": [ALEX] for d in range(7)}, **extra)


def monthly(day, people=(ALEX,)):
    return chore("monthly", month_day=day, who={"am": list(people)})


def once(day, since=date(2027, 1, 1)):
    return chore("once", date=day.isoformat(), who={"am": [ALEX]}, since=since)
