// Search and choose from a list: assignees, labels, departments.
//
//   const picker = createPicker({
//     label: tr('tasks.assignees'),
//     selected: [{ id, text, badge }],
//     search: async (text) => [{ id, text, badge }],   // called on focus with ''
//     isSingle: false,
//     onChange: (items) => {},
//   });
//   picker.element, picker.items, picker.ids

import { debounce, h, uniqueId } from '../lib/dom.js';
import { t, tr } from '../lib/i18n.js';
import { announce } from './announcer.js';

const SEARCH_DELAY = 200;

export function createPicker({ label, hint, selected = [], search, isSingle = false, onChange = () => {} }) {
  let items = [...selected];
  let options = [];
  let active = -1;
  let searches = 0;

  const id = uniqueId('picker');
  const chips = h('ul', { class: 'chips' });
  const list = h('ul', { class: 'picker-list', id: `${id}-list`, role: 'listbox', 'aria-label': label, hidden: true });
  const input = h('input', {
    id, type: 'text', role: 'combobox', autocomplete: 'off', placeholder: tr('common.search'),
    'aria-expanded': 'false', 'aria-autocomplete': 'list', 'aria-controls': `${id}-list`,
  });
  const element = h('div', { class: 'field picker' },
    h('label', { for: id }, label), hint && h('p', { class: 'field-hint' }, hint), chips,
    h('div', { class: 'picker-box' }, input, list));

  const isChosen = (option) => items.some((item) => item.id === option.id);

  function drawChips() {
    chips.replaceChildren(...items.map((item) => h('li', { class: 'chip' }, item.text,
      h('button', {
        type: 'button', class: 'chip-remove', 'aria-label': tr('common.remove_item', { name: item.text }),
        onclick: () => { change(items.filter((other) => other.id !== item.id)); input.focus(); },
      }, '\u00d7'))));
  }

  function change(next) {
    items = next;
    drawChips();
    drawOptions();
    onChange(items);
  }

  function choose(option) {
    if (isSingle) {
      change([option]);
      close();
    } else change(isChosen(option) ? items.filter((item) => item.id !== option.id) : [...items, option]);
    input.value = '';
  }

  function drawOptions() {
    list.replaceChildren(...options.map((option, position) => h('li', {
      id: `${id}-${position}`,
      role: 'option',
      class: position === active ? 'is-active' : null,
      'aria-selected': String(isChosen(option)),
      // Keep the focus in the input: a blur would close the list before the click.
      onpointerdown: (event) => event.preventDefault(),
      onclick: () => choose(option),
    }, option.text, option.badge && h('span', { class: 'badge' }, option.badge))));
    if (!options.length) list.append(h('li', { class: 'picker-empty' }, tr('common.nothing_found')));
    if (active >= 0) input.setAttribute('aria-activedescendant', `${id}-${active}`);
    else input.removeAttribute('aria-activedescendant');
    list.children[active]?.scrollIntoView({ block: 'nearest' });
  }

  async function open() {
    const mine = (searches += 1);
    let found;
    try {
      found = await search(input.value.trim());
    } catch {
      found = [];
    }
    if (mine !== searches || document.activeElement !== input) return;
    options = found;
    active = -1;
    list.hidden = false;
    input.setAttribute('aria-expanded', 'true');
    drawOptions();
    if (input.value) announce(t('common.found', { count: options.length }));
  }

  function close() {
    searches += 1;
    active = -1;
    list.hidden = true;
    input.setAttribute('aria-expanded', 'false');
    input.removeAttribute('aria-activedescendant');
  }

  input.addEventListener('focus', open);
  input.addEventListener('click', () => { if (list.hidden) open(); });
  input.addEventListener('input', debounce(open, SEARCH_DELAY));
  input.addEventListener('blur', close);
  input.addEventListener('keydown', (event) => {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      if (list.hidden) open();
      else if (options.length) {
        const step = event.key === 'ArrowDown' ? 1 : -1;
        active = (active + step + options.length) % options.length;
        drawOptions();
      }
    } else if (event.key === 'Enter') {
      // Enter in a picker never submits the form around it.
      event.preventDefault();
      if (options[active]) choose(options[active]);
    } else if (event.key === 'Escape' && !list.hidden) {
      event.preventDefault();
      event.stopPropagation();
      close();
    } else if (event.key === 'Backspace' && !input.value && items.length) change(items.slice(0, -1));
  });

  drawChips();
  return {
    element,
    get items() { return items; },
    get ids() { return items.map((item) => item.id); },
    set(next) { items = [...next]; drawChips(); },
  };
}

// A search over options that are already loaded.
export const searchIn = (options) => async (text) => {
  const words = text.toLowerCase().split(/\s+/);
  return options.filter((option) => words.every((word) => option.text.toLowerCase().includes(word)));
};
