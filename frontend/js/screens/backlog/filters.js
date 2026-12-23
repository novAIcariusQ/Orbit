// Search and filters of the list. Their state lives in the address.
//
//   const bar = createFilters({ filters, onChange: (changes) => {}, onClear: () => {} });
//   await bar.sync(query);   // take the state of a new address
//
// `changes` maps names of TaskQuery to a text or a list of values.

import { api } from '../../lib/api.js';
import { debounce, h } from '../../lib/dom.js';
import { t, tr } from '../../lib/i18n.js';
import { openDialog } from '../../ui/dialog.js';
import { field } from '../../ui/form.js';
import { personPicker } from '../../ui/people.js';
import { createPicker, searchIn } from '../../ui/picker.js';

const SEARCH_DELAY = 250;
const STATES = ['open', 'closed', 'all'];
const DEFAULT_STATE = 'open';
const LISTS = ['org', 'repo', 'project', 'status', 'label', 'assignee', 'milestone'];

export const FILTER_NAMES = ['q', 'state', ...LISTS];

const stateOf = (query) => query.get('state') ?? DEFAULT_STATE;

export const isFiltered = (query) =>
  query.has('q') || stateOf(query) !== DEFAULT_STATE || LISTS.some((name) => query.has(name));

// The address without filters, the sorting kept.
export function withoutFilters(query) {
  const rest = new URLSearchParams();
  for (const name of ['sort', 'order']) if (query.has(name)) rest.set(name, query.get(name));
  return rest;
}

function optionsOf(filters) {
  const logins = new Map(filters.organizations.map(({ id, login }) => [id, login]));
  const owned = (separator, name) => (row) => ({
    id: row.id, text: `${logins.get(row.organization_id)}${separator}${row[name]}`, owner: row.organization_id,
  });
  const named = ({ key, name }) => ({ id: key, text: name });
  return {
    org: filters.organizations.map(({ id, login }) => ({ id, text: login })),
    repo: filters.repositories.map(owned('/', 'name')),
    project: filters.projects.map(owned(' / ', 'title')),
    status: filters.statuses.map(named),
    label: filters.labels.map(named),
    milestone: filters.milestones.map(named),
  };
}

export function createFilters({ filters, onChange, onClear }) {
  const options = optionsOf(filters);
  const people = new Map(); // id to name
  const panels = new Set();
  let query = new URLSearchParams();

  const isOffered = ({ owner }, organizations) => !owner || !organizations.length || organizations.includes(owner);

  function change(name, ids) {
    const changes = { [name]: ids };
    if (name === 'org') {
      for (const owned of ['repo', 'project']) {
        const offered = options[owned].filter((option) => isOffered(option, ids)).map(({ id }) => id);
        changes[owned] = query.getAll(owned).filter((id) => offered.includes(id));
      }
    }
    onChange(changes);
  }

  const changeState = (state) => onChange({ state: state === DEFAULT_STATE ? null : state });

  const itemOf = (name, id) => {
    const text = name === 'assignee'
      ? people.get(id)
      : options[name].find((option) => option.id === id)?.text;
    return { id, text: text ?? t('backlog.filters.unknown') };
  };
  const itemsOf = (name) => query.getAll(name).map((id) => itemOf(name, id));

  // Only ids travel in the address, and a link from a colleague may hold any of them.
  async function loadPeople() {
    const missing = query.getAll('assignee').filter((id) => !people.has(id));
    await Promise.all(missing.map(async (id) => {
      const person = await api.get(`/people/${id}`).catch(() => null);
      if (person) people.set(id, person.name);
    }));
  }

  function picker(name) {
    const label = tr(`backlog.filters.${name}`);
    const pass = (items) => change(name, items.map(({ id }) => id));
    if (name === 'assignee') {
      const remember = (items) => items.forEach(({ id, text }) => people.set(id, text));
      return personPicker({ label, onChange: (items) => { remember(items); pass(items); } });
    }
    const offered = () => options[name].filter((option) => isOffered(option, query.getAll('org')));
    return createPicker({ label, onChange: pass, search: (text) => searchIn(offered())(text) });
  }

  const stateSelect = () => h('select', { onchange: ({ target }) => changeState(target.value) },
    STATES.map((value) => h('option', { value }, tr(`backlog.state.${value}`))));

  // The same controls stand above the list on wide screens and in the drawer of a phone.
  function createPanel() {
    const state = stateSelect();
    const pickers = LISTS.map((name) => [name, picker(name)]);
    const panel = {
      state: field({ label: tr('backlog.filters.state'), control: state }),
      pickers: pickers.map(([, { element }]) => element),
      sync() {
        state.value = stateOf(query);
        for (const [name, control] of pickers) control.set(itemsOf(name));
      },
    };
    panels.add(panel);
    panel.sync();
    return panel;
  }

  async function openDrawer() {
    const panel = createPanel();
    await openDialog({
      title: tr('backlog.filters.title'),
      kind: 'drawer',
      content: (close) => h('div', { class: 'backlog-drawer' }, panel.state, panel.pickers,
        h('button', { type: 'button', class: 'button button-primary', onclick: () => close() },
          tr('backlog.filters.show_results'))),
    });
    panels.delete(panel);
  }

  const search = h('input', {
    type: 'search', autocomplete: 'off', maxlength: 200,
    oninput: debounce(() => {
      if (search.value.trim() !== (query.get('q') ?? '')) onChange({ q: search.value.trim() });
    }, SEARCH_DELAY),
  });
  const drawerButton = h('button', { type: 'button', class: 'button backlog-drawer-button', onclick: openDrawer });
  const active = h('div', { class: 'backlog-active', role: 'group', 'aria-label': tr('backlog.filters.active') });
  const inline = createPanel();

  const chip = (name, text, remove) => h('li', { class: 'chip' },
    h('span', null, h('span', { class: 'muted' }, tr(`backlog.filters.${name}`), ': '), text),
    h('button', {
      type: 'button', class: 'chip-remove', 'aria-label': () => t('common.remove_item', { name: text() }), onclick: remove,
    }, '\u00d7'));

  function drawActive() {
    const state = stateOf(query);
    const chips = LISTS.flatMap((name) => itemsOf(name).map(({ id, text }) =>
      chip(name, () => text, () => change(name, query.getAll(name).filter((other) => other !== id)))));
    if (state !== DEFAULT_STATE) {
      chips.unshift(chip('state', tr(`backlog.state.${state}`), () => changeState(DEFAULT_STATE)));
    }
    const hadFocus = active.contains(document.activeElement);
    active.replaceChildren(...isFiltered(query) ? [h('ul', { class: 'chips' }, chips),
      h('button', { type: 'button', class: 'button button-small', onclick: onClear }, tr('backlog.filters.clear'))] : []);
    // The chip that was pressed is gone: stay in the row, or go on from the search.
    if (hadFocus) (active.querySelector('button') ?? search).focus();
    drawerButton.replaceChildren(h('span', null, () => (chips.length
      ? t('backlog.filters.title_active', { count: chips.length }) : t('backlog.filters.title'))));
  }

  return {
    element: h('div', { class: 'backlog-filters', role: 'search' },
      h('div', { class: 'backlog-search' }, field({ label: tr('backlog.filters.q'), control: search }), inline.state),
      drawerButton,
      h('div', { class: 'backlog-pickers' }, inline.pickers),
      active),
    async sync(next) {
      query = next;
      const q = query.get('q') ?? '';
      if (search.value.trim() !== q) search.value = q;
      await loadPeople();
      if (query !== next) return;
      for (const panel of panels) panel.sync();
      drawActive();
    },
  };
}
