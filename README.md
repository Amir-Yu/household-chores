# Household Chores

A Home Assistant integration that answers one question: **who is in charge of what, and when?**

- A **Chores** page in the sidebar: tasks, times of day, and a weekly table of who is on duty.
- Several people in one slot take turns.
- One turn can be given to someone else without changing the rota.
- A dashboard card: today and tomorrow, this week, or history.
- Optional reminders on the phone of whoever is on duty.
- One sensor per chore.

There is no ticking off, no points and no approvals.

## Install

1. In HACS, add this repository as a custom repository of type **Integration**, then install it.
2. Restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration** and pick **Household Chores**.

## Set up people

Each household member needs a Person under **Settings → People**. For reminders, they also need the Home Assistant Companion app on their phone, linked to that Person. Turn reminders on for each chore.

Only administrators can add, edit, delete or swap. Everyone else can view.

## Dashboard card

Add **Household Chores** from the card list, or:

```yaml
type: custom:chore-rota-card
view: today   # today, week or history
```

## History

Each turn is recorded when its time passes. It says **whose turn it was**, not whether the chore was done. Turns changed by hand are marked with who the rota had. History starts on the day of installation and is kept for two years.

Deleting the integration under **Devices & services** also deletes all chores and history. To keep them, don't delete it: restarting, reloading and updating are safe.

## Development

```sh
uv venv -p 3.14 .venv && uv pip install -p .venv/bin/python -r requirements_test.txt
.venv/bin/pytest
node --test tests/js/*.mjs
```
