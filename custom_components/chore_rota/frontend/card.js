// Dashboard card: today and tomorrow, this week, or history.
import { dateName, t, weekdayName } from './i18n.js';
import { addDays, firstWeekday, isUpcoming, nowIn, weekGrid, weekStart, weekdayOf } from './logic.js';
import { BASE_CSS, changeTurn, el, turnRow, watch } from './picker.js';

const VIEWS = ['today', 'week', 'history'];
const PERIODS = [[7, 'week'], [30, 'month'], [365, 'year']];

const CSS = `${BASE_CSS}
  ha-card { padding: 16px; display: block; }
  h2 { font-size: 18px; margin: 0 0 8px; }
  h3 { font-size: 14px; margin: 12px 0 4px; }
  td, th { white-space: nowrap; font-size: 13px; }
  .now { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin: 6px 0; }
  .bar { height: 14px; border-radius: 4px; background: var(--primary-color); }
  .name { width: 90px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .track { flex: 1; }
  .list { max-height: 260px; overflow-y: auto; }
`;

class HouseholdChoresCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: 'open' });
    this._body = el('div');
    this.shadowRoot.append(el('style', { textContent: CSS }), el('ha-card', {}, this._body));
    this._view = 'today';
    this._days = 7;
    this._chore = '';
    this._request = 0;
  }

  static getConfigElement() { return document.createElement('chore-rota-card-editor'); }

  static getStubConfig() { return { view: 'today' }; }

  setConfig(config) {
    const view = config.view ?? 'today';
    if (!VIEWS.includes(view)) throw new Error(`Unknown view: ${view}`);
    this._view = view;
    if (this._hass) this._refresh();
  }

  getCardSize() { return 4; }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._start();
  }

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
    const request = ++this._request;
    let content;
    try {
      content = await this[`_${this._view}`]();
    } catch (err) {
      content = [el('span', { class: 'error' }, err.message)];
    }
    // A slower, older answer must not replace a newer one.
    if (request === this._request) this._body.replaceChildren(el('h2', {}, t('title')), ...content);
  }

  _call(type, data = {}) {
    return this._hass.callWS({ type: `chore_rota/${type}`, ...data });
  }

  async _today() {
    const { today, people, is_admin: admin } = await this._call('config');
    const { turns } = await this._call('turns', { start: today, end: addDays(today, 1) });
    const now = nowIn(this._hass.config.time_zone);
    if (!turns.length) return [el('span', { class: 'muted' }, t('no_turns'))];
    return [today, addDays(today, 1)].flatMap((day) => {
      const dayTurns = turns.filter((turn) => turn.date === day)
        .sort((a, b) => a.chore_name.localeCompare(b.chore_name) || a.time.localeCompare(b.time));
      return dayTurns.length ? [
        el('h3', {}, day === today ? t('today') : t('tomorrow')),
        ...dayTurns.map((turn) => turnRow(turn, admin && isUpcoming(turn, now)
          ? () => changeTurn(this.shadowRoot, this._hass, turn, people) : null)),
      ] : [];
    });
  }

  async _week() {
    const { today } = await this._call('config');
    const start = weekStart(today, firstWeekday(this._hass.locale));
    const { turns } = await this._call('turns', { start, end: addDays(start, 6) });
    const grid = weekGrid(turns, start);
    if (!grid.length) return [el('span', { class: 'muted' }, t('no_turns'))];
    const days = Array.from({ length: 7 }, (_, i) => addDays(start, i));
    const mark = (i) => (days[i] === today ? 'now' : '');
    return [el('div', { class: 'scroll' }, el('table', {},
      el('tr', {}, el('th'), ...days.map((day, i) => el('th', { class: mark(i) }, weekdayName(weekdayOf(day))))),
      ...grid.flatMap((chore) => [
        el('tr', {}, el('th', { colSpan: 8 }, chore.choreName)),
        ...chore.rows.map((row) => el('tr', {}, el('th', {}, row.slotName),
          ...row.cells.map((name, i) => el('td', { class: mark(i) }, name ?? '')))),
      ])))];
  }

  async _history() {
    const { chores } = await this._call('config');
    if (!chores.some((c) => c.id === this._chore)) this._chore = '';
    const { entries, counts } = await this._call('history', {
      days: this._days, ...(this._chore && { chore_id: this._chore }),
    });
    const name = (value, id) => value ?? (id === '' ? t('nobody') : t('removed'));
    const most = Math.max(1, ...counts.map((c) => c.turns));
    const filters = el('div', { class: 'row' },
      ...PERIODS.map(([days, label]) => el('button', {
        class: this._days === days ? 'on' : '',
        onclick: () => { this._days = days; this._refresh(); },
      }, t(label))),
      el('select', {
        'ariaLabel': t('all_chores'),
        onchange: (e) => { this._chore = e.target.value; this._refresh(); },
      },
      el('option', { value: '' }, t('all_chores')),
      ...chores.map((c) => el('option', { value: c.id, selected: c.id === this._chore }, c.name))));
    if (!entries.length) return [filters, el('span', { class: 'muted' }, t('no_history'))];
    return [
      filters,
      el('h3', {}, t('turns_per_person')),
      ...counts.map((count) => el('div', { class: 'row' },
        el('span', { class: 'name' }, count.name ?? t('removed')),
        el('span', { class: 'track' }, el('div', { class: 'bar', style: `width:${(count.turns / most) * 100}%` })),
        el('span', {}, String(count.turns)))),
      el('h3', {}, t('day_by_day')),
      el('div', { class: 'list' }, ...entries.map((item) => el('div', { class: 'turn' },
        el('span', { class: 'muted' }, dateName(item.date)),
        el('span', { class: 'grow' }, `${item.chore_name} · ${item.slot_name}`),
        el('span', { class: 'person' }, item.swapped
          ? t('instead', {
            person: name(item.person_name, item.person_id),
            rota: item.rota_name ?? t('nobody'),
          })
          : name(item.person_name, item.person_id))))),
    ];
  }
}

class HouseholdChoresCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = config;
    const select = el('select', {
      onchange: (e) => {
        this._config = { ...this._config, view: e.target.value };
        this.dispatchEvent(new CustomEvent('config-changed', {
          detail: { config: this._config }, bubbles: true, composed: true,
        }));
      },
    }, ...VIEWS.map((view) => el('option', {
      value: view, selected: (config.view ?? 'today') === view,
    }, t(`view_${view}`))));
    this.replaceChildren(el('label', {}, `${t('view')} `, select));
  }
}

if (!customElements.get('chore-rota-card')) {
  customElements.define('chore-rota-card', HouseholdChoresCard);
  customElements.define('chore-rota-card-editor', HouseholdChoresCardEditor);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: 'chore-rota-card', name: 'Household Chores', description: 'Who is in charge of what.',
  });
}
