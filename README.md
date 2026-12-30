<p align="center"><img src="https://raw.githubusercontent.com/Amir-Yu/household-chores/main/custom_components/chore_rota/brand/icon@2x.png" width="128" alt="Household Chores icon"></p>

# Household Chores

[![Open your Home Assistant instance and add this repository to HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Amir-Yu&repository=household-chores&category=integration)

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/R5W72C4HNU)

A Home Assistant integration that answers one question: **who is in charge of what, and when?**

- A **Chores** page in the sidebar: tasks, times of day, and a weekly table of who is on duty.
- Several people in one slot take turns.
- One turn can be given to someone else without changing the rota.
- A dashboard card: today and tomorrow, this week, or history.
- Optional reminders on the phone of whoever is on duty.
- One sensor per chore.
- A calendar of who is on duty, on Home Assistant's Calendar page.

There is no ticking off, no points and no approvals.

## Screenshots

The names are made up.

The **Chores** page:

![The Chores page, showing who is on duty over the coming days](https://raw.githubusercontent.com/Amir-Yu/household-chores/main/docs/images/page.png)

Editing a chore, with the weekly table of who is on duty:

![The chore form: task, days, times of day and a table of people](https://raw.githubusercontent.com/Amir-Yu/household-chores/main/docs/images/form.png)

The dashboard card's three views (today, week and history):

![Three dashboard cards: today and tomorrow, this week, and history](https://raw.githubusercontent.com/Amir-Yu/household-chores/main/docs/images/cards.png)

## Install

Needs Home Assistant 2025.1 or newer and [HACS](https://hacs.xyz/).

1. Press the button below, or in HACS add `https://github.com/Amir-Yu/household-chores` as a custom repository of type **Integration**. Then download it.

   [![Open your Home Assistant instance and add this repository to HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Amir-Yu&repository=household-chores&category=integration)

2. Restart Home Assistant.
3. Press the button below, or go to **Settings → Devices & services → Add integration** and pick **Household Chores**.

   [![Open your Home Assistant instance and start setting up Household Chores.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=chore_rota)

## Set up people

Each household member needs a Person under **Settings → People**. For reminders, they also need the Home Assistant Companion app on their phone, linked to that Person. Turn reminders on for each chore. To stop reminders for one person, untick them under **Phone reminders** on the Chores page.

Only administrators can add, edit, delete or swap. Everyone else can view.

## Dashboard card

Add **Household Chores** from the card list, or:

```yaml
type: custom:chore-rota-card
view: today   # today, week or history
```

## Calendar

The integration adds a **Household Chores** calendar. Each turn is a 30-minute entry such as "Walk the dog: Dana". It follows the rota, including turns changed by hand; past entries match the history. It is read-only, and is not copied to Google or other external calendars.

## History

Each turn is recorded when its time passes. It says **whose turn it was**, not whether the chore was done. Turns changed by hand are marked with who the rota had. History starts on the day of installation and is kept for two years.

Deleting the integration under **Devices & services** also deletes all chores and history. To keep them, don't delete it: restarting, reloading and updating are safe.

## Development

```sh
uv venv -p 3.14 .venv && uv pip install -p .venv/bin/python -r requirements_test.txt
.venv/bin/pytest
node --test tests/js/*.mjs
```

## License

[MIT](LICENSE)
