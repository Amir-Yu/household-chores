// The Chores page: who is on duty, the list of chores and the form.
import { dateName, t, weekdayName } from './i18n.js';
import {
  addDays, cellKey, firstWeekday, isUpcoming, nowIn, onlyOne, orderedWeekdays, parseTime,
} from './logic.js';
import { BASE_CSS, changeTurn, el, pickPeople, turnRow, watch } from './picker.js';

const CSS = `${BASE_CSS}
  :host { display: block; min-height: 100vh; background: var(--primary-background-color);
    color: var(--primary-text-color); }
  header { display: flex; align-items: center; gap: 8px; height: 56px; padding: 0 12px;
    background: var(--app-header-background-color); color: var(--app-header-text-color);
    font-size: 20px; }
  main { max-width: 760px; margin: 0 auto; padding: 16px; display: flex; flex-direction: column;
    gap: 16px; }
  section { background: var(--card-background-color); border-radius: 12px; padding: 16px; }
  h2 { font-size: 16px; margin: 0 0 8px; }
  h3 { font-size: 14px; margin: 12px 0 4px; }
  .row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin: 6px 0; }
  .grow { flex: 1; }
  .field { width: 100%; box-sizing: border-box; }
  td button { width: 100%; border: 0; min-height: 36px; }
`;

const newId = () => `s${Math.random().toString(36).slice(2, 10)}`;

const blankDraft = (today) => ({
  id: null, name: '', repeat: 'weekly', date: today, weekdays: [0, 1, 2, 3, 4, 5, 6], month_day: 1,
  slots: [{ id: newId(), name: t('morning'), time: '07:00' }], who: {}, reminders: false,
});

const describe = (chore) => {
  if (chore.repeat === 'once') return t('once_on', { date: dateName(chore.date) });
  if (chore.repeat === 'monthly') {
    return chore.month_day ? t('day_n', { n: chore.month_day }) : `${t('every_month')} · ${t('last_day')}`;
  }
  return chore.weekdays.length === 7 ? t('every_day') : chore.weekdays.map((d) => weekdayName(d)).join(', ');
};

class HouseholdChoresPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: 'open' });
    this._menu = document.createElement('ha-menu-button');
    this._duty = el('section');
    this._list = el('section');
    this._people = el('section', { hidden: true });
    this._form = el('section', { hidden: true });
    this.shadowRoot.append(
      el('style', { textContent: CSS }),
      el('header', {}, this._menu, t('title')),
      el('main', {}, this._form, this._duty, this._list, this._people),
    );
    this._draft = null;
    this._save = onlyOne(() => this._send());
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    this._menu.hass = hass;
    if (first) this._start();
  }

  set narrow(narrow) { this._menu.narrow = narrow; }

  connectedCallback() { if (this._hass && !this._stop) this._start(); }

  disconnectedCallback() {
    this._stop?.();
    this._stop = null;
  }

  _start() {
    this._stop = watch(this._hass, () => this._refresh());
    this._refresh();
  }

  async _refresh() {
    try {
      this._config = await this._hass.callWS({ type: 'chore_rota/config' });
      const { today } = this._config;
      ({ turns: this._turns } = await this._hass.callWS(
        { type: 'chore_rota/turns', start: today, end: addDays(today, 6) }));
    } catch (err) {
      this._duty.replaceChildren(el('span', { class: 'error' }, err.message));
      return;
    }
    // The open form is left alone so nothing typed is lost.
    this._drawDuty();
    this._drawList();
    this._drawPeople();
  }

  _drawDuty() {
    const { today, people, is_admin: admin } = this._config;
    const now = nowIn(this._hass.config.time_zone);
    const days = [...new Set(this._turns.map((turn) => turn.date))];
    const label = (day) => (day === today ? t('today')
      : day === addDays(today, 1) ? t('tomorrow') : dateName(day));
    this._duty.replaceChildren(
      el('h2', {}, t('on_duty')),
      days.length === 0 && el('span', { class: 'muted' }, t('no_turns')) || '',
      ...days.flatMap((day) => [
        el('h3', {}, label(day)),
        ...this._turns.filter((turn) => turn.date === day).map((turn) => turnRow(
          turn,
          admin && isUpcoming(turn, now)
            ? () => changeTurn(this.shadowRoot, this._hass, turn, people) : null,
        )),
      ]),
    );
  }

  _drawList() {
    const { chores, is_admin: admin, today } = this._config;
    const sorted = [...chores].sort((a, b) => a.name.localeCompare(b.name));
    this._list.replaceChildren(
      el('div', { class: 'row' },
        el('h2', { class: 'grow' }, t('all_chores')),
        admin && el('button', { class: 'primary', onclick: () => this._open(blankDraft(today)) }, t('add'))),
      sorted.length === 0 ? el('span', { class: 'muted' }, t('no_chores')) : '',
      ...sorted.map((chore) => {
        const actions = el('span', { class: 'row' });
        const draw = () => actions.replaceChildren(
          el('button', { onclick: () => this._open(structuredClone(chore)) }, t('edit')),
          el('button', { onclick: confirm }, t('delete')));
        const confirm = () => actions.replaceChildren(
          el('span', {}, t('delete_confirm')),
          el('button', {
            class: 'primary',
            onclick: () => this._hass.callWS({ type: 'chore_rota/delete', chore_id: chore.id }),
          }, t('yes')),
          el('button', { onclick: draw }, t('no')));
        if (admin) draw();
        return el('div', { class: 'row' },
          el('span', { class: 'grow' }, el('strong', {}, chore.name), ' ',
            el('span', { class: 'muted' }, describe(chore))),
          actions);
      }),
    );
  }

  _drawPeople() {
    const { people, is_admin: admin } = this._config;
    this._people.hidden = !admin || people.length === 0;
    this._people.replaceChildren(
      el('h2', {}, t('phone_reminders')),
      el('span', { class: 'muted' }, t('phone_reminders_hint')),
      ...people.map((person) => el('label', { class: 'row' },
        el('input', {
          type: 'checkbox', checked: person.notify,
          onchange: (e) => this._hass.callWS({
            type: 'chore_rota/set_notify', person_id: person.id, enabled: e.target.checked,
          }),
        }),
        person.has_phone ? person.name : `${person.name} (${t('no_phone')})`)),
    );
  }

  _open(draft) {
    draft.date ??= this._config.today;
    draft.month_day ??= 1;
    if (!draft.weekdays.length) draft.weekdays = [0, 1, 2, 3, 4, 5, 6];
    this._draft = draft;
    this._error = '';
    this._drawForm();
    this._form.scrollIntoView();
  }

  _close() {
    this._draft = null;
    this._form.hidden = true;
    this._form.replaceChildren();
  }

  async _send() {
    const d = this._draft;
    try {
      await this._hass.callWS({
        type: 'chore_rota/save',
        chore: {
          id: d.id, name: d.name, repeat: d.repeat, date: d.date, weekdays: d.weekdays,
          month_day: d.month_day, slots: d.slots, who: d.who, reminders: d.reminders,
        },
      });
      this._close();
    } catch (err) {
      this._error = err.message;
      this._drawForm();
    }
  }

  _drawForm() {
    const d = this._draft;
    const redraw = () => this._drawForm();
    const choice = (label, on, pick) => el('button', {
      type: 'button', class: on ? 'on' : '', onclick: () => { pick(); redraw(); },
    }, label);
    const slotLabels = new Map(d.slots.map((s) => [s.id, el('th', {}, s.name)]));

    this._form.hidden = false;
    this._form.replaceChildren(
      el('h2', {}, d.id ? t('edit_chore') : t('new_chore')),
      el('h3', {}, t('task')),
      el('input', {
        class: 'field', value: d.name, maxLength: 100, 'ariaLabel': t('task'),
        oninput: (e) => { d.name = e.target.value; },
      }),
      el('h3', {}, t('when')),
      el('div', { class: 'row' },
        choice(t('on_date'), d.repeat === 'once', () => { d.repeat = 'once'; }),
        choice(t('repeats'), d.repeat !== 'once', () => { if (d.repeat === 'once') d.repeat = 'weekly'; })),
      this._whenDetails(choice),
      el('h3', {}, t('times')),
      ...d.slots.map((slot) => el('div', { class: 'row' },
        el('input', {
          value: slot.name, maxLength: 50, 'ariaLabel': t('slot_name'),
          oninput: (e) => { slot.name = e.target.value; slotLabels.get(slot.id).textContent = slot.name; },
        }),
        // A plain text box: a time input crashes the Home Assistant Mac app.
        el('input', {
          type: 'text', value: slot.time, placeholder: '07:00', size: 5, maxLength: 5,
          'ariaLabel': t('slot_time'),
          oninput: (e) => { slot.time = parseTime(e.target.value); },
          onchange: (e) => { e.target.value = slot.time; },
        }),
        d.slots.length > 1 && el('button', {
          type: 'button', onclick: () => { d.slots = d.slots.filter((s) => s !== slot); redraw(); },
        }, t('remove')))),
      el('button', {
        type: 'button', disabled: d.slots.length >= 24,
        onclick: () => { d.slots.push({ id: newId(), name: '', time: '16:00' }); redraw(); },
      }, t('add_time')),
      el('h3', {}, t('who')),
      this._whoTable(slotLabels),
      el('label', { class: 'row' },
        el('input', {
          type: 'checkbox', checked: d.reminders,
          onchange: (e) => { d.reminders = e.target.checked; redraw(); },
        }),
        t('reminders')),
      this._error && el('p', { class: 'error', role: 'alert' }, this._error),
      el('div', { class: 'row' },
        el('button', { type: 'button', class: 'primary', onclick: () => this._save() }, t('save')),
        el('button', { type: 'button', onclick: () => this._close() }, t('cancel'))),
    );
  }

  _whenDetails(choice) {
    const d = this._draft;
    if (d.repeat === 'once') {
      return el('input', {
        type: 'date', value: d.date, 'ariaLabel': t('date'),
        oninput: (e) => { d.date = e.target.value; },
      });
    }
    const first = firstWeekday(this._hass.locale);
    return el('div', {},
      el('div', { class: 'row' },
        choice(t('every_week'), d.repeat === 'weekly', () => { d.repeat = 'weekly'; }),
        choice(t('every_month'), d.repeat === 'monthly', () => { d.repeat = 'monthly'; })),
      d.repeat === 'weekly'
        ? el('div', { class: 'row' },
          ...orderedWeekdays(first).map((day) => choice(weekdayName(day), d.weekdays.includes(day), () => {
            d.weekdays = d.weekdays.includes(day)
              ? d.weekdays.filter((x) => x !== day) : [...d.weekdays, day];
          })),
          choice(t('every_day'), false, () => { d.weekdays = [0, 1, 2, 3, 4, 5, 6]; }))
        : el('label', { class: 'row' }, t('day_of_month'),
          el('select', { onchange: (e) => { d.month_day = Number(e.target.value); } },
            ...Array.from({ length: 31 }, (_, i) => el('option', {
              value: i + 1, selected: d.month_day === i + 1,
            }, String(i + 1))),
            el('option', { value: 0, selected: d.month_day === 0 }, t('last_day')))));
  }

  _whoTable(slotLabels) {
    const d = this._draft;
    const { people } = this._config;
    const weekly = d.repeat === 'weekly';
    const days = weekly
      ? orderedWeekdays(firstWeekday(this._hass.locale)).filter((day) => d.weekdays.includes(day))
      : [null];
    const byId = new Map(people.map((p) => [p.id, p]));
    const describePerson = (id) => {
      const person = byId.get(id);
      if (!person) return t('nobody');
      return d.reminders && !person.has_phone ? `${person.name} (${t('no_phone')})` : person.name;
    };
    const cell = (slot, day) => {
      const key = cellKey(d.repeat, slot.id, day);
      const button = el('button', { type: 'button' });
      const label = () => { button.textContent = (d.who[key] ?? []).map(describePerson).join(' / ') || '—'; };
      label();
      button.addEventListener('click', () => pickPeople(this.shadowRoot, {
        title: [slot.name, weekly ? weekdayName(day, 'long') : null].filter(Boolean).join(' · '),
        people, selected: d.who[key] ?? [],
        onChange: (list) => { d.who[key] = list; label(); },
      }));
      return el('td', {}, button);
    };
    return el('div', { class: 'scroll' }, el('table', {},
      weekly && el('tr', {}, el('th'), ...days.map((day) => el('th', {}, weekdayName(day)))),
      ...d.slots.map((slot) => el('tr', {}, slotLabels.get(slot.id), ...days.map((day) => cell(slot, day))))));
  }
}

if (!customElements.get('chore-rota-panel')) {
  customElements.define('chore-rota-panel', HouseholdChoresPanel);
}
