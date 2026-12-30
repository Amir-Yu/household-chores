import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  addDays, cellKey, firstWeekday, isUpcoming, nowIn, onlyOne, orderedWeekdays, parseTime, pickerOptions, togglePerson, weekGrid, weekStart,
} from '../../custom_components/chore_rota/frontend/logic.js';
import { watch } from '../../custom_components/chore_rota/frontend/picker.js';

test('week starts on the chosen day', () => {
  assert.equal(weekStart('2027-01-06', 6), '2027-01-03');
  assert.equal(weekStart('2027-01-03', 6), '2027-01-03');
  assert.equal(weekStart('2027-01-03', 0), '2026-12-28');
});

test('adding days crosses months', () => assert.equal(addDays('2027-01-31', 1), '2027-02-01'));

test('ordered weekdays', () => assert.deepEqual(orderedWeekdays(6), [6, 0, 1, 2, 3, 4, 5]));

test('first weekday follows the profile setting', () => {
  assert.equal(firstWeekday({ first_weekday: 'sunday', language: 'en' }), 6);
  assert.equal(firstWeekday({ first_weekday: 'monday', language: 'en' }), 0);
  assert.equal(firstWeekday({ first_weekday: 'language', language: 'en-US' }), 6);
  assert.equal(firstWeekday(undefined), 0);
});

test('tap order is turn order', () => {
  assert.deepEqual(togglePerson(['a'], 'b'), ['a', 'b']);
  assert.deepEqual(togglePerson(['a', 'b'], 'a'), ['b']);
});

test('cell keys', () => {
  assert.equal(cellKey('weekly', 'am', 5), 'am:5');
  assert.equal(cellKey('monthly', 'am', null), 'am');
});

test('now is read in the Home Assistant time zone', () => {
  const instant = new Date('2027-01-06T23:30:00Z');
  assert.deepEqual(nowIn('Asia/Jerusalem', instant), { date: '2027-01-07', time: '01:30' });
});

test('a turn is upcoming until its time', () => {
  const now = { date: '2027-01-06', time: '07:00' };
  assert.equal(isUpcoming({ date: '2027-01-06', time: '07:00' }, now), false);
  assert.equal(isUpcoming({ date: '2027-01-06', time: '07:01' }, now), true);
  assert.equal(isUpcoming({ date: '2027-01-07', time: '00:00' }, now), true);
});

const turn = (date, time, slot, person) => ({
  date, time, chore_id: 'c', chore_name: 'Walk', slot_id: slot, slot_name: slot, person_id: 'p', person_name: person,
});

test('week grid places turns by day and slot', () => {
  const grid = weekGrid([
    turn('2027-01-03', '16:00', 'pm', 'Sam'),
    turn('2027-01-03', '07:00', 'am', 'Kim'),
    turn('2027-01-04', '07:00', 'am', null),
    turn('2027-01-10', '07:00', 'am', 'Alex'),
  ], '2027-01-03');
  assert.deepEqual(grid.map((c) => c.choreName), ['Walk']);
  assert.deepEqual(grid[0].rows.map((r) => r.slotId), ['am', 'pm']);
  assert.deepEqual(grid[0].rows[0].cells, ['Kim', 'nobody', null, null, null, null, null]);
});

test('a removed person stays listed so they can be taken out', () => {
  const people = [{ id: 'person.sam', name: 'Sam' }];
  assert.deepEqual(pickerOptions(people, ['person.gone'], 'removed person'),
    [...people, { id: 'person.gone', name: 'removed person' }]);
  assert.deepEqual(pickerOptions(people, ['person.sam'], 'x'), people);
});

test('a second click while saving is ignored', async () => {
  let calls = 0;
  let release;
  const save = onlyOne(() => { calls += 1; return new Promise((done) => { release = done; }); });
  const first = save();
  save();
  assert.equal(calls, 1);
  release();
  await first;
  save();
  assert.equal(calls, 2);
});

const fakeConnection = (failures) => {
  const state = { subscribed: 0, stopped: 0, listeners: {} };
  return Object.assign(state, {
    subscribeMessage: async () => {
      if (failures-- > 0) throw new Error('unknown_command');
      state.subscribed += 1;
      return () => { state.stopped += 1; };
    },
    addEventListener: (name, fn) => { state.listeners[name] = fn; },
    removeEventListener: (name) => { delete state.listeners[name]; },
  });
};
const settle = () => new Promise((done) => setTimeout(done, 30));

test('watching retries, resubscribes after a reconnect and stops cleanly', async () => {
  const connection = fakeConnection(1);
  let refreshed = 0;
  const stop = watch({ connection }, () => { refreshed += 1; }, 5);
  await settle();
  assert.equal(connection.subscribed, 1);
  assert.equal(refreshed, 1);
  connection.listeners.ready();
  await settle();
  assert.equal(connection.subscribed, 2);
  assert.equal(refreshed, 2);
  stop();
  assert.equal(connection.stopped, 1);
  assert.equal(connection.listeners.ready, undefined);
});

test('typed times are tidied to HH:MM', () => {
  for (const [typed, want] of [['7', '07:00'], ['7:05', '07:05'], ['1930', '19:30'], ['730', '07:30'],
    [' 16.00 ', '16:00'], ['07:00', '07:00'], ['25:00', '25:00'], ['soon', 'soon'], ['', '']]) {
    assert.equal(parseTime(typed), want);
  }
});

test('no time inputs: their wheel picker crashes the Home Assistant Mac app', () => {
  const panel = readFileSync(new URL('../../custom_components/chore_rota/frontend/panel.js', import.meta.url), 'utf8');
  assert.doesNotMatch(panel, /type: 'time'/);
});
