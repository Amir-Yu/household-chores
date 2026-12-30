// Pure helpers, no DOM. Dates are "YYYY-MM-DD"; weekdays are Monday=0.
import { t } from './i18n.js';

const utc = (date) => new Date(`${date}T00:00:00Z`);

export const addDays = (date, days) => {
  const d = utc(date);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
};

export const weekdayOf = (date) => (utc(date).getUTCDay() + 6) % 7;

export const weekStart = (today, first) => addDays(today, -((weekdayOf(today) - first + 7) % 7));

export const orderedWeekdays = (first) => [0, 1, 2, 3, 4, 5, 6].map((i) => (first + i) % 7);

const NAMES = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'];

export const firstWeekday = (locale) => {
  const set = NAMES.indexOf(locale?.first_weekday);
  if (set >= 0) return set;
  try {
    const info = new Intl.Locale(locale.language);
    return ((info.getWeekInfo?.() ?? info.weekInfo).firstDay + 6) % 7;
  } catch {
    return 0;
  }
};

export const cellKey = (repeat, slotId, weekday) =>
  repeat === 'weekly' ? `${slotId}:${weekday}` : slotId;

export const togglePerson = (list, id) =>
  list.includes(id) ? list.filter((p) => p !== id) : [...list, id];

export const nowIn = (timeZone, instant = new Date()) => {
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-GB', {
    timeZone, year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  }).formatToParts(instant).map((p) => [p.type, p.value]));
  return { date: `${parts.year}-${parts.month}-${parts.day}`, time: `${parts.hour}:${parts.minute}` };
};

export const isUpcoming = (turn, now) => `${turn.date} ${turn.time}` > `${now.date} ${now.time}`;

// Turns of one week as chore → slot rows → seven cells.
export const weekGrid = (turns, start) => {
  const chores = new Map();
  for (const turn of turns) {
    const day = Math.round((utc(turn.date) - utc(start)) / 86400000);
    if (day < 0 || day > 6) continue;
    if (!chores.has(turn.chore_id)) {
      chores.set(turn.chore_id, { choreId: turn.chore_id, choreName: turn.chore_name, slots: new Map() });
    }
    const { slots } = chores.get(turn.chore_id);
    if (!slots.has(turn.slot_id)) {
      slots.set(turn.slot_id, {
        slotId: turn.slot_id, slotName: turn.slot_name, time: turn.time, cells: Array(7).fill(null),
      });
    }
    slots.get(turn.slot_id).cells[day] = turn.person_name ?? t('nobody');
  }
  return [...chores.values()]
    .sort((a, b) => a.choreName.localeCompare(b.choreName))
    .map(({ slots, ...chore }) => ({
      ...chore,
      rows: [...slots.values()].sort((a, b) => a.time.localeCompare(b.time))
        .map(({ time, ...row }) => row),
    }));
};

// People to offer in a cell, including chosen ones who no longer exist.
export const pickerOptions = (people, selected, removedName) => [
  ...people,
  ...selected.filter((id) => !people.some((p) => p.id === id)).map((id) => ({ id, name: removedName })),
];

// Ignores further calls until the running one has finished.
export const onlyOne = (fn) => {
  let running = false;
  return async (...args) => {
    if (running) return;
    running = true;
    try {
      await fn(...args);
    } finally {
      running = false;
    }
  };
};

// "7", "730" or "19.30" → "HH:MM". Anything else is left for the server to reject.
export const parseTime = (text) => {
  const value = text.trim();
  const match = value.match(/^(\d{1,2})[:.]?(\d{2})?$/);
  if (!match) return value;
  const [hour, minute] = [Number(match[1]), Number(match[2] ?? 0)];
  if (hour > 23 || minute > 59) return value;
  return `${String(hour).padStart(2, '0')}:${String(minute).padStart(2, '0')}`;
};
