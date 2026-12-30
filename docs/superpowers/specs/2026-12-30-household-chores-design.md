# Household Chores: design

## Intent

Answer one question for a household: **who is in charge of what, and when?** The motivating case is a chore done twice a day, every day, on a fixed weekly rota. The tool is generic: any household can enter its own people and chores.

Existing projects were either built around points, approvals and ticking off (TaskMate, ChoreOps), or lacked times of day and reminders (Chore Rotation). The aim is something in between, and simple.

## Goals

- Add a chore on one screen: task, when, who.
- Show a fixed weekly rota with several times a day and a person per slot.
- Let several people take turns in one slot.
- Change the person for a single turn by hand, without touching the rota.
- Show who is on duty, on the chores page and on dashboards, including one card with every chore.
- Look back at whose turn it was.
- Optionally remind the person on duty on their phone.

## Non-goals

Ticking off, completion history (who actually did it), overdue warnings, points, rewards, approvals, balancing workloads.

## Anti-goals

It has failed if entering such a rota needs more than one chore, if anyone has to confirm anything, or if the page needs explaining.

## Constraints

- A Home Assistant custom integration with its own sidebar page, installed through HACS as a custom repository. No separate add-on, and no other frontend installs.
- People are Home Assistant Person entries. Reminders need the Home Assistant Companion app on that person's phone.
- No real household names in the repository, including examples and tests.

## Approaches

| Approach | Trade-off |
|---|---|
| **A. Integration with its own page (chosen)** | Direct access to people, phones and dashboards. Updates need a restart. |
| B. Add-on (separate app) | Runs on its own, but only on installs with add-ons, and needs extra plumbing. |
| C. Built-in calendar plus automation | Little to build, but no form or week table, and turn-taking is a workaround. |
| Use an existing project | Too complicated, or too simple. |

## Design

### A chore

- **Task:** a name.
- **When:** one of
  - **Once:** a date.
  - **Weekly:** one or more weekdays. All seven means daily.
  - **Monthly:** a day of the month, or the last day.
- **Times a day:** one or more named slots, each with a time (for example Morning 07:00, Afternoon 16:00). A new chore has one.
- **Who:** per slot, one person, several who take turns, or nobody (no turn then).
- **Reminders:** a switch, off by default.

### The page

- **On duty:** turns for the next 7 days, today first, each with chore, time and person.
- **Chores:** a list with add, edit and delete.
- **Form:** everything on one screen (mockup option B). For weekly chores, "Who" is a table of slots by the chosen weekdays. Otherwise it is one row per slot.

Example, with made-up names:

| | Sun | Mon | Tue | Wed | Thu | Fri | Sat |
|---|---|---|---|---|---|---|---|
| Morning | Dana | Dana | Kim | Kim | Alex | Alex | Sam, then Dana |
| Afternoon | Sam | Sam | Alex | Alex | Dana | Dana | Kim |

### Taking turns

The order of names is the order of turns, so the first name goes first. A slot moves to the next person each time it comes up: week by week for a weekly chore, month by month for a monthly one. Turns are worked out from the chore's start date, so restarts and missed reminders do not shift them. Changing the people in a slot restarts that slot's order from that day; other slots keep theirs. Changing how the chore repeats restarts them all.

### Changing one turn

An administrator taps a turn (on the Chores page or the card's today view) and picks another person, or nobody, for that day only. The turn is marked as changed, and "Back to rota" undoes it. The order of turns does not shift. Reminders, the sensor and history use the new person. Turns whose time has passed cannot be changed.

### Dashboards

One sensor per chore. Its state is the person on duty: the latest of today's turns whose time has passed, otherwise today's first, otherwise the next one. Attributes list the date, slot and upcoming turns.

### Dashboard card

One card showing all chores, added from the dashboard's card list. It comes with the integration, so there is nothing extra to install. A card setting chooses one of three views:

- **Today and tomorrow** (default): each chore's turns with time and person.
- **This week:** a table of every chore by day and slot, with today highlighted. On a narrow screen it scrolls sideways.

- **History:** turns per person as bars, and a day-by-day list. The viewer picks week, month or year, and all chores or one.

Apart from changing one turn, the card is for viewing only. Everyone who can see the dashboard can see it.

### History

Each turn is recorded automatically once its time passes, with date, chore, slot and person. The record keeps the names as they were, so editing or deleting a chore or person does not change the past. Turns that passed while Home Assistant was off are filled in at the next start, from the rota as saved then.

History exists because turns can be changed by hand: a changed turn is kept with the new person and marked, naming who the rota had ("Sam instead of Alex"). Counts go to the person who had the turn.

It records whose turn it was, not whether the chore was done. It starts on the day of installation.

### Reminders

At the slot's time, if the chore's switch is on, the person on duty gets a notification with the chore and slot name. The phone is found from the person's Companion app. If none is found, the form says so next to the name. A reminder missed while Home Assistant was off is not sent later.

### Calendar

One read-only calendar, "Household Chores", provided by the integration. Each turn is a 30-minute event titled "chore: person", with the slot name as description. Past events come from history, later ones from the rota. Turns for nobody are left out. Events are not written into other calendars: Home Assistant's calendar actions cannot change or delete an event, so copies would go stale.

### Reminders per person

Administrators can switch reminders off for a person on the Chores page. Everyone starts switched on. A reminder is sent only if the chore's switch and the person's are both on.

## Calls I made (please check)

1. Only administrators add or edit chores. Everyone else can view.
2. The week table starts on the day set in Home Assistant.
3. A monthly day that a month lacks, such as the 31st, falls on the last day.
4. One reminder switch per chore, plus one per person.
5. A removed person shows as "nobody" until you reassign the slot.
6. A finished one-date chore drops off the list the next day.
7. English only at first, with text kept in translation files so Hebrew can be added.
8. The card starts on "Today and tomorrow".
9. History is kept for two years.
10. History periods are rolling: the last 7, 30 or 365 days.
11. "This week" is the current calendar week; one-date and monthly chores appear on the days they fall in it.

## Left to the builder

Storage format, frontend technique for the page, how to find a person's notify service, and file layout. Keep the scheduling and turn-taking logic separate from Home Assistant so it can be tested on its own.

## Naming

The internal domain is `chore_rota` (card type `custom:chore-rota-card`), renamed from `household_chores` on 2026-12-30 because another project already uses that name. The display name stays "Household Chores". The plan still shows the old names.
