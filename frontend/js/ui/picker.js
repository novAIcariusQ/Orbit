// Search and choose from a list: assignees, labels, departments.
//
//   const picker = createPicker({
//     label: tr('tasks.assignees'),
//     selected: [{ id, text, badge }],
//     search: async (text) => [{ id, text, badge }],   // called on focus with ''
//     isSingle: false,
//     isRequired: false,          // the form around it refuses an empty choice
//     isOptional: false,          // the label says so; for forms, not for filters
//     onChange: (items) => {},
//   });
//   picker.element, picker.items, picker.ids

import { debounce, h, uniqueId } from '../lib/dom.js';
import { t, tr } from '../lib/i18n.js';
import { announce } from './announcer.js';
import { field } from './form.js';
import { placeNear } from './placement.js';

const SEARCH_DELAY = 200;

export function createPicker({
  label, hint, selected = [], search, isSingle = false, isRequired = false, isOptional = false,
  onChange = () => {},
}) {
  let items = [...selected];
  let options = [];
  let active = -1;
  let searches = 0;
  let isOpen = false;
  let following;

  const id = uniqueId('picker');
  const chips = h('ul', { class: 'chips' });
  const list = h('ul', {
    class: 'picker-list', id: `${id}-list`, role: 'listbox', 'aria-label': label, popover: 'manual',
    // A list that scrolls would otherwise take the focus on Tab, close and lose it.
    tabindex: '-1',
  });
  const input = h('input', {
    id, type: 'text', role: 'combobox', autocomplete: 'off', placeholder: tr('common.search'),
    'aria-expanded': 'false', 'aria-autocomplete': 'list', 'aria-controls': `${id}-list`,
    'aria-required': isRequired ? 'true' : null,
  });
  const element = field({ label, hint, control: input, body: [chips, input, list], isOptional });
  element.classList.add('picker');

  const isChosen = (option) => items.some((item) => item.id === option.id);

  function drawChips() {
    chips.replaceChildren(...items.map((item) => h('li', { class: 'chip' }, item.text,
      h('button', {
        type: 'button', class: 'chip-remove', 'aria-label': tr('common.remove_item', { name: item.text }),
        onclick: () => { change(items.filter((other) => other.id !== item.id)); input.focus(); },
      }, '\u00d7'))));
  }

  // The input holds the search, not the choice, so `required` would test the wrong thing.
  function validate() {
    if (isRequired) input.setCustomValidity(items.length ? '' : t('errors.missing'));
  }

  function change(next) {
    items = next;
    drawChips();
    drawOptions();
    validate();
    if (isRequired) input.dispatchEvent(new Event('change', { bubbles: true }));
    onChange(items);
  }

  function choose(option) {
    const wasFiltered = input.value !== '';
    input.value = '';
    if (isSingle) {
      change([option]);
      close();
      return;
    }
    change(isChosen(option) ? items.filter((item) => item.id !== option.id) : [...items, option]);
    if (wasFiltered) open();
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
    if (!options.length) {
      list.append(h('li', {
        class: 'picker-empty', role: 'option', 'aria-disabled': 'true', 'aria-selected': 'false',
      }, tr('common.nothing_found')));
    }
    if (active >= 0) input.setAttribute('aria-activedescendant', `${id}-${active}`);
    else input.removeAttribute('aria-activedescendant');
    place();
    list.children[active]?.scrollIntoView({ block: 'nearest' });
  }

  function place() {
    if (!isOpen) return;
    if (!input.isConnected) {
      setOpen(false);
      return;
    }
    list.style.width = `${input.offsetWidth}px`;
    placeNear(list, input);
  }

  // The list lies above the page: it does not scroll with it or make way for a keyboard.
  function followInput() {
    following = new AbortController();
    const { signal } = following;
    addEventListener('scroll', ({ target }) => { if (target !== list) place(); }, { capture: true, passive: true, signal });
    for (const name of ['resize', 'scroll']) visualViewport.addEventListener(name, place, { signal });
  }

  function setOpen(next) {
    if (isOpen === next) return;
    isOpen = next;
    // A list that left the page with its form has closed by itself.
    if (list.isConnected) list.togglePopover(next);
    input.setAttribute('aria-expanded', String(next));
    if (next) followInput();
    else following.abort();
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
    setOpen(true);
    drawOptions();
    if (input.value) announce(t('common.found', { count: options.length }));
  }

  function close() {
    searches += 1;
    active = -1;
    setOpen(false);
    input.removeAttribute('aria-activedescendant');
  }

  input.addEventListener('focus', open);
  input.addEventListener('click', () => { if (!isOpen) open(); });
  input.addEventListener('input', debounce(open, SEARCH_DELAY));
  input.addEventListener('blur', close);
  input.addEventListener('keydown', (event) => {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      if (!isOpen) open();
      else if (options.length) {
        const step = event.key === 'ArrowDown' ? 1 : -1;
        active = (active + step + options.length) % options.length;
        drawOptions();
      }
    } else if (event.key === 'Enter') {
      // Enter in a picker never submits the form around it.
      event.preventDefault();
      if (options[active]) choose(options[active]);
    } else if (event.key === 'Escape' && isOpen) {
      event.preventDefault();
      event.stopPropagation();
      close();
    } else if (event.key === 'Backspace' && !input.value && items.length) change(items.slice(0, -1));
  });

  drawChips();
  validate();
  return {
    element,
    get items() { return items; },
    get ids() { return items.map((item) => item.id); },
    set(next) { items = [...next]; drawChips(); validate(); },
  };
}

// A search over options that are already loaded.
export const searchIn = (options) => async (text) => {
  const words = text.toLowerCase().split(/\s+/);
  return options.filter((option) => words.every((word) => option.text.toLowerCase().includes(word)));
};
