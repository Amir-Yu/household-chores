// DOM helpers shared by the page and the card. Names only ever go in as text.
import { t } from './i18n.js';
import { pickerOptions, togglePerson } from './logic.js';

export const el = (tag, props = {}, ...children) => {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else if (key === 'class') node.className = value;
    else if (value !== undefined && value !== false) node[key] = value;
  }
  node.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return node;
};

export const BASE_CSS = `
  button, input, select { font: inherit; color: inherit; }
  button { background: none; border: 1px solid var(--divider-color); border-radius: 8px;
    padding: 6px 12px; cursor: pointer; }
  button.on, button.primary { background: var(--primary-color); color: var(--text-primary-color, #fff);
    border-color: var(--primary-color); }
  input, select { background: var(--card-background-color); border: 1px solid var(--divider-color);
    border-radius: 8px; padding: 6px 8px; }
  .muted { color: var(--secondary-text-color); }
  .error { color: var(--error-color); }
  .scroll { overflow-x: auto; }
  table { border-collapse: collapse; width: 100%; }
  td, th { border: 1px solid var(--divider-color); padding: 6px; text-align: center; }
  .turn { display: flex; gap: 8px; align-items: baseline; width: 100%; text-align: start;
    border: 0; border-radius: 0; padding: 6px 0; border-bottom: 1px solid var(--divider-color); }
  div.turn { cursor: default; }
  .turn .grow { flex: 1; }
  .turn .person { font-weight: 600; }
  .overlay { position: fixed; inset: 0; background: rgba(0,0,0,.5); display: flex;
    align-items: center; justify-content: center; z-index: 10; }
  .dialog { background: var(--card-background-color); color: var(--primary-text-color);
    border-radius: 12px; padding: 16px; min-width: 240px; max-height: 80vh; overflow: auto;
    display: flex; flex-direction: column; gap: 8px; }
`;

const dialog = (root, title, build) => {
  const box = el('div', { class: 'dialog', role: 'dialog' });
  const overlay = el('div', { class: 'overlay', onclick: (e) => e.target === overlay && close() }, box);
  const close = () => overlay.remove();
  const draw = () => box.replaceChildren(el('strong', {}, title), ...build(close, draw));
  draw();
  root.append(overlay);
};

// Form cell: tap people in turn order.
export const pickPeople = (root, { title, people, selected, onChange }) => {
  let list = [...selected];
  dialog(root, title, (close, draw) => [
    el('span', { class: 'muted' }, t('who_hint')),
    ...pickerOptions(people, list, t('removed')).map((p) => el('button', {
      type: 'button', class: list.includes(p.id) ? 'on' : '',
      onclick: () => { list = togglePerson(list, p.id); onChange(list); draw(); },
    }, list.includes(p.id) && list.length > 1 ? `${list.indexOf(p.id) + 1}. ${p.name}` : p.name)),
    el('button', { type: 'button', onclick: close }, t('done')),
  ]);
};

// One turn: another person, nobody, or back to the rota.
export const changeTurn = (root, hass, turn, people) => {
  let error = '';
  dialog(root, `${turn.chore_name} · ${turn.slot_name}`, (close, draw) => {
    const set = async (personId) => {
      try {
        await hass.callWS({
          type: 'chore_rota/set_turn', chore_id: turn.chore_id, date: turn.date,
          slot_id: turn.slot_id, person_id: personId,
        });
        close();
      } catch (err) {
        error = err.message;
        draw();
      }
    };
    return [
      ...people.map((p) => el('button', {
        class: p.id === turn.person_id ? 'on' : '', onclick: () => set(p.id),
      }, p.name)),
      el('button', { onclick: () => set('') }, t('nobody')),
      turn.swapped && el('button', { onclick: () => set(null) }, t('back_to_rota')),
      error && el('span', { class: 'error' }, error),
      el('button', { onclick: close }, t('close')),
    ].filter(Boolean);
  });
};

// A line in an "on duty" list; a button when it can be changed.
export const turnRow = (turn, onTap) => el(
  onTap ? 'button' : 'div', { class: 'turn', onclick: onTap },
  el('span', { class: 'muted' }, turn.time),
  el('span', { class: 'grow' }, `${turn.chore_name} · ${turn.slot_name}`),
  turn.swapped && el('span', { class: 'muted' }, t('changed')),
  el('span', { class: 'person' }, turn.person_name ?? t('nobody')),
);

// Keeps `refresh` running after every server change, for as long as the element is shown.
export const watch = (hass, refresh, retryMs = 5000) => {
  let unsubscribe = null;
  let timer = null;
  let attempt = 0;
  const subscribe = async () => {
    const mine = ++attempt;
    clearTimeout(timer);
    try {
      // Resubscribing is done here, so that a failure is retried.
      const stop = await hass.connection.subscribeMessage(
        refresh, { type: 'chore_rota/subscribe' }, { resubscribe: false });
      if (mine !== attempt) { stop(); return; }
      unsubscribe = stop;
      refresh(); // picks up anything missed while not listening
    } catch {
      if (mine === attempt) timer = setTimeout(subscribe, retryMs);
    }
  };
  hass.connection.addEventListener('ready', subscribe); // after a reconnect
  subscribe();
  return () => {
    attempt += 1;
    clearTimeout(timer);
    hass.connection.removeEventListener('ready', subscribe);
    Promise.resolve(unsubscribe?.()).catch(() => {});
  };
};
