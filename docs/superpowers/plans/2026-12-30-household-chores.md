# Household Chores Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Home Assistant integration that shows who is in charge of which chore and when, with a chores page, a dashboard card, optional phone reminders and a whose-turn history.

**Architecture:** Pure Python modules hold the chore model, turn-taking and history rules. A manager ties them to Home Assistant (storage, a once-a-minute tick, reminders), exposed through sensors and websocket commands. The page and card are plain JavaScript web components served by the integration, with no build step.

**Tech Stack:** Python 3.14, Home Assistant custom integration, pytest with pytest-homeassistant-custom-component, vanilla ES modules tested with `node --test`.

**Spec:** `docs/superpowers/specs/2026-12-30-household-chores-design.md`

## Global Constraints

- Domain `household_chores`, name "Household Chores", single config entry, installed through HACS as a custom repository. `hacs.json` minimum Home Assistant `2025.1.0`.
- No third-party Python or JavaScript requirements at runtime. No frontend build step.
- No real household names anywhere in the repository. Use Dana, Alex, Sam, Kim.
- English only. All UI text lives in `strings.json`, `translations/en.json` and `frontend/i18n.js`.
- No ticking off, completion tracking, points, rewards or approvals.
- Only administrators add, edit or delete chores.
- Reminders are per chore and off by default.
- History is kept 730 days. Periods are rolling: 7, 30 or 365 days.
- **Do not run `git commit` unless the user has asked for commits.** Each task ends with a checkpoint instead. Never add a Claude attribution line.
- Run Python tests with `.venv/bin/pytest`, JavaScript tests with `node --test tests/js/`.

## Review Focus

1. Editing one cell of a rota must not restart the turn order of other cells (Task 2).
2. Saving a chore after today's slot time must not create history or a reminder for that passed time (Task 3).
3. A slot time skipped or repeated by daylight saving is recorded exactly once (Task 3).
4. A person with no phone, or a failing notify call, must not stop other reminders or the history (Task 4).
5. Bad input (blank name, no weekdays, bad time, new one-date chore in the past) is rejected with a message, and nothing is saved (Task 1).

## File Structure

```
custom_components/household_chores/
  manifest.json  const.py  __init__.py  config_flow.py
  strings.json   translations/en.json
  models.py      chore dataclasses and validation (pure)
  schedule.py    which days, whose turn (pure)
  history.py     recording and counting turns (pure)
  manager.py     storage, minute tick, reminders
  sensor.py      one sensor per chore
  websocket.py   commands for the page and card
  frontend/      logic.js  i18n.js  picker.js  panel.js  card.js
tests/           test_models.py  test_schedule.py  test_history.py
                 test_manager.py  test_ha.py  js/logic.test.mjs
hacs.json  README.md  requirements_test.txt  pyproject.toml  .gitignore
```

---

### Task 1: Chore model and validation

**Files:**
- Create: `requirements_test.txt`, `pyproject.toml`, `custom_components/__init__.py`, `custom_components/household_chores/{__init__.py,const.py,models.py}`
- Test: `tests/test_models.py`
- Modify: `.gitignore` (keep `.superpowers/`; add `.venv/`, `__pycache__/`)

**Interfaces:**
- Produces:
  - `Slot(id: str, name: str, time: datetime.time)`
  - `Chore(id: str, name: str, repeat: str, date: date | None, weekdays: tuple[int, ...], month_day: int | None, slots: tuple[Slot, ...], who: dict[str, tuple[str, ...]], since: dict[str, date], reminders: bool, overrides: dict[str, str])`
  - `overrides` is keyed `"<YYYY-MM-DD>|<slot_id>"`; the value is a person id, or `""` for nobody that time. `chore_from_input` ignores any `overrides` in the input and keeps those of `previous` whose slot still exists.
  - `repeat` is `"once"`, `"weekly"` or `"monthly"`. `weekdays` uses Monday=0. `month_day` is 1–31, or 0 for the last day.
  - `cell_key(chore_repeat: str, slot_id: str, weekday: int | None) -> str`: `"<slot>:<weekday>"` for weekly, else `"<slot>"`.
  - `chore_from_input(data: dict, today: date, previous: Chore | None = None) -> Chore`, raising `ChoreError(ValueError)`. Generates missing ids with `uuid4().hex`.
  - `chore_to_dict(chore) -> dict`, `chore_from_dict(data) -> Chore` (JSON-safe, round-trips).
  - `const.DOMAIN = "household_chores"`

`requirements_test.txt`: `pytest-homeassistant-custom-component==0.13.375`, `home-assistant-frontend==20260930.5`, `habluetooth<10` (10 breaks this pytest plugin). `pyproject.toml`: pytest `testpaths = ["tests"]`, `asyncio_mode = "auto"`, `pythonpath = ["."]`.

- [ ] **Step 1: Set up the environment**

Run: `uv venv -p 3.14 .venv && uv pip install -p .venv/bin/python -r requirements_test.txt`
Expected: installs without errors.

- [ ] **Step 2: Write the failing tests**

```python
TODAY = date(2027, 1, 6)  # Wednesday
BASE = {"name": "Walk the dog", "repeat": "weekly", "weekdays": [0, 5],
        "slots": [{"id": "am", "name": "Morning", "time": "07:00"}],
        "who": {"am:0": ["person.alex"], "am:5": ["person.alex", "person.sam"]}}

def test_valid_chore_round_trips():
    chore = chore_from_input(BASE, TODAY)
    assert chore.reminders is False
    assert chore.since == {"am:0": TODAY, "am:5": TODAY}
    assert chore_from_dict(chore_to_dict(chore)) == chore

@pytest.mark.parametrize("patch", [
    {"name": "  "}, {"weekdays": []}, {"weekdays": [7]}, {"slots": []},
    {"slots": [{"id": "am", "name": "Morning", "time": "25:00"}]},
    {"repeat": "yearly"},
    {"repeat": "once", "date": "2027-01-05"},
    {"repeat": "monthly", "month_day": 32},
])
def test_bad_input_rejected(patch):
    with pytest.raises(ChoreError):
        chore_from_input({**BASE, **patch}, TODAY)

def test_unknown_and_empty_cells_dropped():
    chore = chore_from_input({**BASE, "who": {"am:0": [], "am:3": ["person.kim"]}}, TODAY)
    assert chore.who == {}
```

- [ ] **Step 3: Run `.venv/bin/pytest tests/test_models.py`** — Expected: FAIL (import error).
- [ ] **Step 4: Implement `models.py` and `const.py`**

`since` rule: a cell keeps its previous date when its people list is unchanged **and** `repeat`, `date` and `month_day` are unchanged; otherwise it gets `today`. A past `date` is rejected only when it differs from `previous.date`.

- [ ] **Step 5: Run the tests** — Expected: PASS. **Checkpoint.**

---

### Task 2: Schedule and turn-taking

**Files:**
- Create: `custom_components/household_chores/schedule.py`
- Test: `tests/test_schedule.py`

**Interfaces:**
- Consumes: Task 1.
- Produces:
  - `Turn(date: date, time: time, chore_id: str, chore_name: str, slot_id: str, slot_name: str, person_id: str, swapped: bool)`
  - `occurs_on(chore, day: date) -> bool`
  - `turns_between(chore, start: date, end: date) -> list[Turn]` (inclusive, sorted by date then time; empty cells give no turn)
  - `current_turn(chore, now: datetime) -> Turn | None`

- [ ] **Step 1: Write the failing tests**

```python
def who(chore, start, end):
    return [t.person_id for t in turns_between(chore, start, end)]

def test_two_people_alternate_week_by_week():
    # Saturdays from 9 Jan 2027, order Alex then Sam
    assert who(saturday_chore, date(2027,1,9), date(2027,1,30)) == [ALEX, SAM, ALEX, SAM]

def test_order_does_not_depend_on_query_start():
    assert who(saturday_chore, date(2027,1,16), date(2027,1,16)) == [SAM]

def test_editing_one_cell_keeps_other_orders():
    edited = chore_from_input(change_monday_person, date(2027,1,13), previous=saturday_and_monday_chore)
    assert who(edited, date(2027,1,16), date(2027,1,16)) == [SAM]

def test_month_end():
    assert occurs_on(monthly(31), date(2027,2,28))
    assert occurs_on(monthly(0), date(2028,2,29))
    assert not occurs_on(monthly(0), date(2027,3,30))

def test_monthly_turns_alternate_each_month():
    assert who(monthly(0, people=[ALEX, SAM], since=date(2027,1,6)), date(2027,1,1), date(2027,3,31)) == [ALEX, SAM, ALEX]

def test_once():
    assert [t.date for t in turns_between(once(date(2027,1,14)), date(2027,1,1), date(2027,12,31))] == [date(2027,1,14)]

def test_current_turn():
    # daily chore: am 07:00 Alex, pm 16:00 Sam
    assert current_turn(c, datetime(2027,1,6,6,0)).slot_id == "am"
    assert current_turn(c, datetime(2027,1,6,15,59)).slot_id == "am"
    assert current_turn(c, datetime(2027,1,6,16,0)).slot_id == "pm"

def test_current_turn_looks_ahead():
    assert current_turn(saturday_chore, datetime(2027,1,10,12,0)).date == date(2027,1,16)
    assert current_turn(once(date(2027,6,1)), datetime(2027,1,6,0,0)).date == date(2027,6,1)
    assert current_turn(once(date(2027,1,1)), datetime(2027,1,6,0,0)) is None
```

```python
def test_override_replaces_one_turn_only():
    c = replace(saturday_chore, overrides={"2027-01-09|am": KIM})
    assert who(c, date(2027,1,9), date(2027,1,23)) == [KIM, SAM, ALEX]

def test_override_nobody():
    c = replace(saturday_chore, overrides={"2027-01-09|am": ""})
    assert who(c, date(2027,1,9), date(2027,1,9)) == []
```

An override applies only on a day the chore occurs, including on an empty cell; `swapped` is True for it.

Build the fixtures with `chore_from_input` and `since` of 2027-01-06.

- [ ] **Step 2: Run `.venv/bin/pytest tests/test_schedule.py`** — Expected: FAIL.
- [ ] **Step 3: Implement `schedule.py`**

Turn index: find the cell's first occurrence on or after `since[cell]`; index = occurrences between it and `day` (weekly: days // 7; monthly: month difference). Person = `people[index % len(people)]`. Days before the first occurrence use a negative index (Python modulo handles it). `current_turn` looks ahead 62 days, and uses `chore.date` directly for one-date chores.

- [ ] **Step 4: Run the tests** — Expected: PASS. **Checkpoint.**

---

### Task 3: History

**Files:**
- Create: `custom_components/household_chores/history.py`
- Test: `tests/test_history.py`

**Interfaces:**
- Consumes: `Turn`, `turns_between`.
- Produces:
  - `due_turns(chores: list[Chore], after: datetime, until: datetime) -> list[tuple[datetime, Turn]]` — aware datetimes; turns with `after < when <= until`, sorted. `until.tzinfo` is the local zone.
  - `entry(turn: Turn, person_name: str | None, rota_name: str | None) -> dict` with keys `date, time, chore_id, chore_name, slot_name, person_id, person_name, swapped, rota_name` (`rota_name` is who the rota had, only when swapped; `Turn` therefore also carries `rota_person_id: str | None`). A turn changed to nobody is recorded too, with `person_id: ""`, and is not counted.
  - `prune(entries: list[dict], today: date, days: int = 730) -> list[dict]`
  - `summarize(entries, today: date, days: int, chore_id: str | None = None) -> dict` → `{"entries": [...newest first], "counts": [{"name": str | None, "turns": int}, ...most first]}`

- [ ] **Step 1: Write the failing tests**

```python
TZ = ZoneInfo("Asia/Jerusalem")

def test_window_is_open_closed():
    found = due_turns([daily_0700], at(1,6,7,0), at(1,7,7,0))
    assert [w for w, _ in found] == [at(1,7,7,0)]

def test_nothing_before_the_last_processed_time():
    assert due_turns([daily_0700], at(1,6,9,0), at(1,6,9,1)) == []

@pytest.mark.parametrize("day", [date(2027,3,26), date(2027,10,31)])  # Israel DST changes
def test_dst_recorded_once(day):
    # daily chore at 02:30 (spring) or 01:30 (autumn); step minute by minute in UTC across the change
    assert count_over_the_night == 1

def test_prune_and_summarize():
    # entries today, 7 days ago, 731 days ago
    assert len(prune(entries, TODAY)) == 2
    assert len(summarize(entries, TODAY, 7)["entries"]) == 1   # 7 days = today and the 6 before
    assert summarize(entries, TODAY, 30)["counts"][0] == {"name": "Alex", "turns": 2}
```

- [ ] **Step 2: Run `.venv/bin/pytest tests/test_history.py`** — Expected: FAIL.
- [ ] **Step 3: Implement `history.py`**

Compare in UTC: `when = datetime.combine(day, time, tzinfo=tz).astimezone(UTC)`, with `after` and `until` converted too. This gives each turn one instant, even on DST days.

- [ ] **Step 4: Run the tests** — Expected: PASS. **Checkpoint.**

---

### Task 4: Integration setup, storage and reminders

**Files:**
- Create: `manifest.json`, `config_flow.py`, `manager.py`, `strings.json`, `translations/en.json`; fill in `__init__.py`
- Test: `tests/conftest.py`, `tests/test_manager.py`

**Interfaces:**
- Consumes: Tasks 1–3.
- Produces `ChoreManager(hass)`, stored in `entry.runtime_data`:
  - `async_load()`, `async_start() -> Callable` (unsubscribe)
  - `chores: dict[str, Chore]`, `history: list[dict]`
  - `async_save(data: dict) -> Chore`, `async_delete(chore_id: str) -> None`
  - `async_tick(now: datetime) -> None`
  - `async_set_turn(chore_id: str, day: date, slot_id: str, person_id: str | None) -> None` — a person id, `""` for nobody, `None` to go back to the rota. Raises `ChoreError` for a passed time, a day the chore does not occur, or an unknown chore or slot. Calls `async_tick` first. Overrides older than 31 days are pruned.
  - `people() -> list[dict]` → `{"id", "name", "has_phone": bool}` from `person.*` states
  - `person_name(person_id) -> str | None`
  - `phone_services(person_id) -> list[str]`
  - `add_listener(callback) -> Callable`, called after any change and at each new day or recorded turn

`manifest.json`: `dependencies: ["http", "frontend", "panel_custom", "websocket_api"]`, `after_dependencies: ["person", "mobile_app"]`, `single_config_entry: true`, `config_flow: true`, `iot_class: "calculated"`, `version: "0.1.0"`. Storage: `Store(hass, 1, DOMAIN)` holding `chores`, `history`, `processed_until`.

- [ ] **Step 1: Write the failing tests** (`enable_custom_integrations` autouse in conftest; use `freezer` and `async_mock_service`)

```python
async def test_reminder_sent_and_recorded(hass, freezer, setup):
    # person.alex has a mobile_app device tracker named "Alex Phone"; chore 07:00, reminders on
    calls = async_mock_service(hass, "notify", "mobile_app_alex_phone")
    await tick_at(manager, "07:00")
    assert calls[0].data == {"title": "Walk the dog", "message": "Morning: your turn"}
    assert manager.history[0]["person_name"] == "Alex"

async def test_no_reminder_when_off(...):            # calls == [], history has 1
async def test_missed_reminder_not_sent_but_recorded(...):
    # processed_until 06:00, first tick at 09:00 -> no calls, one history entry
async def test_saving_after_slot_time_records_nothing(...):
    # save at 09:00 a chore with a 07:00 slot, tick at 09:01 -> history == [], no calls
async def test_one_failing_phone_does_not_stop_others(...):
    # two chores at 07:00; first notify raises HomeAssistantError; second still called, two entries
async def test_person_without_phone(...):            # people()[..]["has_phone"] is False, no error
async def test_removed_person_recorded_as_none(...): # entry["person_name"] is None
async def test_past_one_date_chore_removed_next_day(...):
async def test_swapped_turn_gets_reminder_and_history(...):  # new person only
async def test_passed_turn_cannot_be_changed(...):   # ChoreError
async def test_survives_reload(...):                 # chores, overrides and history equal after reload
async def test_single_instance(...):                 # second config flow aborts
```

- [ ] **Step 2: Run `.venv/bin/pytest tests/test_manager.py`** — Expected: FAIL.
- [ ] **Step 3: Implement**

- `async_tick(now)`: take `due_turns(processed_until, now)`; append entries; send a reminder for each turn of a chore with reminders on whose time is under 2 minutes old; set `processed_until = now`; remove one-date chores dated before today; prune; save.
- `async_save` and `async_delete` call `async_tick(dt_util.now())` **first**, so the old rota is recorded before it changes.
- A new store starts with `processed_until = now`.
- Tick with `async_track_time_change(second=0)`, plus once at start. Guard with an `asyncio.Lock`.
- `phone_services`: person state attribute `device_trackers` → entity registry entry → its `mobile_app` config entry → `notify.mobile_app_<slugify(entry.data["device_name"])>`, kept only if `hass.services.has_service`.
- Call notify with `blocking=True`, catching and logging errors per call.

- [ ] **Step 4: Run all tests** — Expected: PASS. **Checkpoint.**

---

### Task 5: Sensors and websocket commands

**Files:**
- Create: `sensor.py`, `websocket.py`; forward the sensor platform and register commands in `__init__.py`
- Test: `tests/test_ha.py`

**Interfaces:**
- Consumes: `ChoreManager`.
- Produces:
  - Sensor per chore: `unique_id` = chore id, name = chore name, icon `mdi:account-check`. State: person name, `"nobody"` for a removed person, unknown when there is no turn. Attributes: `date`, `time`, `slot`, `upcoming` (next 5 turns).
  - Turn payload: `{date, time: "HH:MM", chore_id, chore_name, slot_id, slot_name, person_id, person_name | null, swapped}`
  - `household_chores/config` → `{chores: [chore_to_dict], people, today, is_admin}`
  - `household_chores/turns {start, end}` → `{turns, today}` (range over 62 days is an error)
  - `household_chores/history {days: 7|30|365, chore_id?}` → `summarize(...)`
  - `household_chores/save {chore}` (admin) → `{chore}`; `ChoreError` → error code `invalid_chore` with its message
  - `household_chores/delete {chore_id}` (admin) → `{}`
  - `household_chores/set_turn {chore_id, date, slot_id, person_id: str | null}` (admin) → `{}`; same error codes as save
  - `household_chores/subscribe` → an empty event on every manager change

- [ ] **Step 1: Write the failing tests** (`hass_ws_client`, and `hass_read_only_access_token` for the non-admin)

```python
async def test_sensor_follows_the_clock(...):      # Alex before 16:00, Sam after the 16:00 tick
async def test_sensor_removed_with_chore(...):
async def test_save_then_config_and_turns(...):
async def test_non_admin_can_read_not_write(...):  # save, delete and set_turn -> error "unauthorized"
async def test_invalid_chore_not_saved(...):       # code "invalid_chore", manager.chores == {}
async def test_range_limit(...):
async def test_subscribe_fires_on_save(...):
```

- [ ] **Step 2: Run `.venv/bin/pytest tests/test_ha.py`** — Expected: FAIL.
- [ ] **Step 3: Implement.** Use `websocket_api.require_admin` for save and delete.
- [ ] **Step 4: Run all tests** — Expected: PASS. **Checkpoint.**

---

### Task 6: The Chores page

**Files:**
- Create: `frontend/{logic.js,i18n.js,picker.js,panel.js}`, `tests/js/logic.test.mjs`
- Modify: `__init__.py` (static path and sidebar panel)
- Test: `tests/test_ha.py`, `tests/js/logic.test.mjs`

**Interfaces:**
- Consumes: Task 5 commands.
- Produces in `logic.js` (no DOM; dates are `"YYYY-MM-DD"`, weekdays Monday=0):
  - `weekStart(today, firstWeekday) -> date`
  - `orderedWeekdays(firstWeekday) -> number[]`
  - `firstWeekday(locale) -> number` — from `hass.locale.first_weekday` (`"sunday"` … `"saturday"`, or `"language"` → `Intl.Locale(locale.language).weekInfo`, falling back to 0)
  - `cellKey(repeat, slotId, weekday)`, matching Python's `cell_key`
  - `togglePerson(list, id) -> string[]` (append at end, or remove: tap order is turn order)
- Produces `i18n.js`: `t(key: string, vars?: object) -> string`
- Produces element `household-chores-panel`; static URL `/household_chores_static/`

- [ ] **Step 1: Write the failing JS tests**

```js
test('week starts on the chosen day', () => {
  assert.equal(weekStart('2027-01-06', 6), '2027-01-03');
  assert.equal(weekStart('2027-01-03', 6), '2027-01-03');
  assert.equal(weekStart('2027-01-03', 0), '2026-12-28');
});
test('ordered weekdays', () => assert.deepEqual(orderedWeekdays(6), [6,0,1,2,3,4,5]));
test('tap order is turn order', () => {
  assert.deepEqual(togglePerson(['a'], 'b'), ['a','b']);
  assert.deepEqual(togglePerson(['a','b'], 'a'), ['b']);
});
test('cell keys', () => {
  assert.equal(cellKey('weekly','am',5), 'am:5');
  assert.equal(cellKey('monthly','am',null), 'am');
});
```

And in `test_ha.py`: `test_panel_and_files_served` — the panel `household-chores` is registered with `require_admin` False, and `GET /household_chores_static/panel.js` returns 200.

- [ ] **Step 2: Run both test commands** — Expected: FAIL.
- [ ] **Step 3: Implement `logic.js` and `i18n.js`; run JS tests** — Expected: PASS.
- [ ] **Step 4: Implement `panel.js` and register it**

`async_register_static_paths` and `panel_custom.async_register_panel` (title "Chores", icon `mdi:broom`, `module_url` ending `?v=<manifest version>`, `cache_headers=False`). Remove the panel on unload.

The page, top to bottom:
- **On duty:** the next 7 days, today first. For admins, tapping a turn not yet passed opens a list of people plus "nobody", and "Back to rota" if it was changed. Changed turns are marked.
- **Chores:** list with Add; Edit and Delete for admins only. Delete asks for confirmation inside the page, not with `confirm()`.
- **Form** (all on one screen): Task; When (On a date → date field / Repeats → Every week with weekday chips and an "every day" shortcut, or Every month with 1–31 or "last day"); Times a day (name and time rows, add/remove); Who; Reminders switch; Save and Cancel.
- **Who:** weekly is a slots × chosen-weekdays table in `orderedWeekdays` order; otherwise one row per slot. A cell opens a list of people; tapping adds or removes; the cell shows names in turn order.
- With Reminders on, mark people whose `has_phone` is false: "no phone app".

Server errors show in the form, which stays filled in. Build DOM with `textContent`, never `innerHTML` with chore or person names. Re-read data on each subscribe event, without discarding an open form. Use Home Assistant CSS variables so light and dark themes work. The table scrolls sideways when narrow.

- [ ] **Step 5: Run all tests** — Expected: PASS. **Checkpoint.**

---

### Task 7: Dashboard card

**Files:**
- Create: `frontend/card.js`
- Modify: `__init__.py` (`frontend.add_extra_js_url`), `frontend/logic.js`, `frontend/i18n.js`
- Test: `tests/js/logic.test.mjs`, `tests/test_ha.py`

**Interfaces:**
- Consumes: Task 5 commands, Task 6 `logic.js`.
- Produces: `custom:household-chores-card`, config `view: "today" | "week" | "history"` (default `"today"`), listed in `window.customCards`, with a config editor.
  - `weekGrid(turns, start) -> [{choreId, choreName, rows: [{slotId, slotName, cells: [string | null] /* 7 */}]}]`

- [ ] **Step 1: Write the failing tests**

```js
test('week grid places turns by day and slot', () => {
  const grid = weekGrid(turns, '2027-01-03');
  assert.equal(grid[0].rows[0].cells[0], 'Kim');
  assert.equal(grid[0].rows[0].cells[6], null);
  assert.equal(grid[0].rows[0].cells[1], t('nobody'));  // person_name null
});
```

And `test_card_module_loaded` in `test_ha.py`: the card URL is in the frontend's extra module URLs.

- [ ] **Step 2: Run both test commands** — Expected: FAIL.
- [ ] **Step 3: Implement**

- **today:** today's and tomorrow's turns grouped by chore. For admins, tapping a turn changes it, as on the page (share the picker in `picker.js`).
- **week:** `weekGrid` table from `weekStart`, today highlighted, scrolls sideways.
- **history:** week/month/year buttons (7/30/365), chore filter, bar per person, day-by-day list limited in height with its own scroll.

Guard `customElements.define` so loading twice does not throw. Unsubscribe in `disconnectedCallback`.

- [ ] **Step 4: Run all tests** — Expected: PASS. **Checkpoint.**

---

### Task 8: Packaging and a real run

**Files:**
- Create: `hacs.json`, `README.md`

- [ ] **Step 1: Write `hacs.json` and `README.md`** (install as custom repository, add the integration, set up Persons and the Companion app, add the card, what history does and does not record).
- [ ] **Step 2: Run everything** — `.venv/bin/pytest -q && node --test tests/js/` — Expected: all pass.
- [ ] **Step 3: Try it in a local Home Assistant**

In a temporary config folder outside the repository, link `custom_components/household_chores`, then run `.venv/bin/hass -c <folder>`. With made-up people, check in a browser:
1. The dog rota (7 days, Morning and Afternoon, one alternating cell) goes in as **one** chore.
2. All three card views, at phone and desktop width, light and dark.
3. A slot set 2 minutes ahead appears in History when its time passes.
4. Swapping one future turn changes only that turn, and "Back to rota" restores it.
5. A non-admin sees the page without Add, Edit, Delete or swapping.
6. No errors in the browser console or the Home Assistant log.

Real phone delivery cannot be checked locally; report it as unverified.

- [ ] **Step 4: Stop the local Home Assistant and report.** Do not install on the live Home Assistant or publish the repository without asking.
