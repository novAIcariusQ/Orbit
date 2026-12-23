// The review queue. The filters and the page live in the address.

import { api } from '../lib/api.js';
import { h } from '../lib/dom.js';
import { t, tr } from '../lib/i18n.js';
import { navigate, reload } from '../lib/router.js';
import { timeElement } from '../lib/time.js';
import { announce } from '../ui/announcer.js';
import { openDialog } from '../ui/dialog.js';
import { field } from '../ui/form.js';
import { pager } from '../ui/pager.js';
import { emptyState, errorState } from '../ui/states.js';
import { statusBadge, STATUSES, typeText, TYPES } from './proposals/parts.js';

const readKnown = (query, name, known) => (known.includes(query.get(name)) ? query.get(name) : '');

const readFilters = (query) => ({
  status: readKnown(query, 'status', STATUSES),
  type: readKnown(query, 'type', TYPES),
});

const readPage = (query) => Math.max(1, Number.parseInt(query.get('page'), 10) || 1);

function addressOf(filters, page = 1) {
  const query = new URLSearchParams(Object.entries(filters).filter(([, value]) => value));
  if (page > 1) query.set('page', page);
  return query.size ? `/proposals?${query}` : '/proposals';
}

async function load(filters, page, signal) {
  const result = await api.get('/proposals', { query: { ...filters, page }, signal });
  // A decision takes a proposal out of a filtered list, so the last page may be gone.
  const last = Math.ceil(result.total / result.page_size);
  return last && page > last ? load(filters, last, signal) : result;
}

const cell = (label, content) => h('td', { 'data-label': tr(label) }, content);

const row = (proposal) => h('tr', null,
  h('td', null, statusBadge(proposal.status)),
  h('td', null, h('a', { class: 'proposal-link', href: `/proposals/${proposal.id}` }, proposal.title)),
  cell('proposals.type', typeText(proposal.type)),
  cell('proposals.author', proposal.author_name
    ? h('span', { class: 'proposal-author' }, proposal.author_name)
    : h('span', { class: 'muted' }, tr('proposals.no_name'))),
  cell('proposals.sent', timeElement(proposal.created_at)));

const COLUMNS = ['status', 'title', 'type', 'author', 'sent'];

const table = (items) => h('table', { class: 'table' },
  h('thead', null, h('tr', null, COLUMNS.map((name) => h('th', { scope: 'col' }, tr(`proposals.${name}`))))),
  h('tbody', null, items.map(row)));

const newLink = () => h('a', { class: 'button', href: '/proposals/new' }, tr('proposals.new'));

function results(page, filters) {
  if (page.items.length) {
    return [
      h('p', { class: 'muted' }, tr('common.found', { count: page.total })),
      table(page.items),
      pager(page, (number) => addressOf(filters, number)),
    ];
  }
  return filters.status || filters.type
    ? [emptyState(tr('common.nothing_found'), tr('proposals.none_match'), h('a', { class: 'button', href: '/proposals' }, tr('proposals.show_all')))]
    : [emptyState(tr('proposals.none'), tr('proposals.none_text'), newLink())];
}

export async function screen({ query, signal }) {
  let filters = readFilters(query);

  const filterSelect = (name, options) => field({
    label: tr(`proposals.${name}`),
    control: h('select', {
      name, value: filters[name], onchange: ({ target }) => navigate(addressOf({ ...filters, [name]: target.value })),
    }, h('option', { value: '' }, tr('proposals.any')), options.map(([value, text]) => h('option', { value }, text))),
  });
  const filterFields = () => h('div', { class: 'proposal-filters' },
    filterSelect('status', STATUSES.map((status) => [status, tr(`proposals.statuses.${status}`)])),
    filterSelect('type', TYPES.map((type) => [type, typeText(type)])));

  const openFilters = () => openDialog({
    title: tr('proposals.filters'),
    kind: 'dialog drawer',
    content: (close) => [
      filterFields(),
      h('div', { class: 'actions' },
        h('button', { type: 'button', class: 'button button-primary', onclick: () => close() }, tr('proposals.show'))),
    ],
  });
  const filtersText = () => {
    const count = Object.values(filters).filter(Boolean).length;
    return count ? t('proposals.filters_active', { count }) : t('proposals.filters');
  };
  const openButton = h('button', { type: 'button', class: 'button proposal-filters-open', onclick: openFilters }, filtersText);
  const bar = filterFields();
  const list = h('div', { class: 'proposal-list' }, results(await load(filters, readPage(query), signal), filters));

  async function redraw(page) {
    const asked = filters;
    let parts;
    list.setAttribute('aria-busy', 'true');
    try {
      const result = await load(asked, page, signal);
      parts = results(result, asked);
      if (asked === filters) announce(t('common.found', { count: result.total }));
    } catch (error) {
      if (error.name === 'AbortError') return;
      parts = [errorState(error, reload)];
    }
    // A slow answer to earlier filters must not replace a newer one.
    if (asked !== filters) return;
    list.removeAttribute('aria-busy');
    list.replaceChildren(...parts.filter(Boolean));
  }

  return {
    title: tr('proposals.queue'),
    actions: newLink(),
    content: h('div', { class: 'proposal-page' }, openButton, bar, list),
    update({ query: next }) {
      const wanted = readFilters(next);
      // Another page starts from the top, like a new screen.
      if (wanted.status === filters.status && wanted.type === filters.type) return false;
      filters = wanted;
      openButton.firstChild.data = filtersText();
      for (const select of bar.querySelectorAll('select')) select.value = filters[select.name];
      redraw(readPage(next));
      return true;
    },
  };
}
