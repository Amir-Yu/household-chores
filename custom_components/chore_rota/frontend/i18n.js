// All text shown by the page and card. Add a language by adding a block here.
const STRINGS = {
  en: {
    title: 'Chores', on_duty: 'On duty', all_chores: 'All chores', add: 'Add chore', edit: 'Edit',
    delete: 'Delete', delete_confirm: 'Delete this chore?', yes: 'Yes', no: 'No',
    no_chores: 'No chores yet.', no_turns: 'Nothing coming up.',
    today: 'Today', tomorrow: 'Tomorrow', nobody: 'nobody', changed: 'changed',
    instead: '{person} instead of {rota}', back_to_rota: 'Back to rota', close: 'Close',
    done: 'Done', new_chore: 'New chore', edit_chore: 'Edit chore', task: 'Task', when: 'When',
    on_date: 'On a date', repeats: 'Repeats', every_week: 'Every week', every_month: 'Every month',
    every_day: 'Every day', date: 'Date', day_of_month: 'Day of the month', last_day: 'Last day',
    times: 'Times a day', slot_name: 'Name', slot_time: 'Time', add_time: '+ Add time',
    remove: 'Remove', morning: 'Morning', who: 'Who', who_hint: 'Tap names in the order of turns.',
    reminders: 'Remind the person on duty on their phone', no_phone: 'no phone app',
    phone_reminders: 'Phone reminders',
    phone_reminders_hint: 'Who gets a reminder for chores that have reminders on.',
    save: 'Save', cancel: 'Cancel', day_n: 'Day {n} of the month', once_on: 'Once, {date}',
    view: 'View', view_today: 'Today and tomorrow', view_week: 'This week', view_history: 'History',
    week: 'Week', month: 'Month', year: 'Year', turns_per_person: 'Turns per person',
    day_by_day: 'Day by day', no_history: 'No turns yet.', removed: 'removed person',
  },
};

export const t = (key, vars = {}) =>
  (STRINGS.en[key] ?? key).replace(/\{(\w+)\}/g, (_, name) => vars[name] ?? '');

export const weekdayName = (weekday, style = 'short') =>
  new Intl.DateTimeFormat('en', { weekday: style, timeZone: 'UTC' })
    .format(new Date(Date.UTC(2024, 0, 1 + weekday))); // 1 Jan 2024 was a Monday

export const dateName = (date) =>
  new Intl.DateTimeFormat('en', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' })
    .format(new Date(`${date}T00:00:00Z`));
