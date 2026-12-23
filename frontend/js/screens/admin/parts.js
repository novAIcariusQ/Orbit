// Parts shared by the administration tabs.

import { errorText } from '../../lib/api.js';
import { h } from '../../lib/dom.js';
import { errorState } from '../../ui/states.js';
import { toast } from '../../ui/toast.js';

export const accountName = (account) => account.github_login ?? account.email;

// What the tab is for, next to its main actions.
export const intro = (text, ...actions) =>
  h('div', { class: 'admin-intro' }, h('p', null, text), actions.length > 0 && h('div', { class: 'actions' }, actions));

// `columns` are live texts. They name the values again when rows turn into cards.
export const dataTable = (label, columns, rows) =>
  h('table', { class: 'table admin-table', 'aria-label': label },
    h('thead', null, h('tr', null, columns.map((column) => h('th', { scope: 'col' }, column)))),
    h('tbody', null, rows));

export const dataRow = (columns, cells) =>
  h('tr', null, cells.map((cell, index) => h('td', { 'data-label': columns[index] }, cell)));

// A button that stands for a request: off while it runs, a failure changes nothing.
export function requestButton({ text, label, run, className = 'button button-small' }) {
  const button = h('button', { type: 'button', class: className, 'aria-label': label, onclick: press }, text);

  async function press() {
    button.disabled = true;
    try {
      await run();
    } catch (error) {
      if (error.name === 'AbortError') return; // the user has left
      toast(errorText(error), { isError: true });
    }
    button.disabled = false;
    // A disabled button loses the focus, and its row may be gone by now.
    if (document.activeElement !== document.body) return;
    const target = button.isConnected ? button : document.querySelector('h1');
    target?.focus({ preventScroll: true });
  }
  return button;
}

// A list that follows the address. `load(query, signal)` returns its elements; a
// failure stays inside the list, and a newer address cancels the older request.
export function pagedRegion({ signal, label, load }) {
  const element = h('div', { class: 'admin-region', role: 'region', 'aria-label': label, tabindex: '-1' });
  let current;
  let latest;

  // Without an address: the same page once more.
  async function show(query = current) {
    current = query;
    latest?.abort();
    latest = new AbortController();
    try {
      element.replaceChildren(...await load(query, AbortSignal.any([signal, latest.signal])));
    } catch (error) {
      if (error.name !== 'AbortError') element.replaceChildren(errorState(error, () => show()));
    }
  }

  async function update(query) {
    await show(query);
    // The page link or the filter that was pressed is gone: go on from the new list.
    if (document.activeElement !== document.body) return;
    element.focus({ preventScroll: true });
    element.scrollIntoView({ block: 'start' });
  }
  return { element, show, update };
}
