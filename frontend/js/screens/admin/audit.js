// The journal: who changed what, with the old and the new values. The address holds
// the filters and the page. Its dates are days as the user sees them, in local time.

import { api, ApiError } from '../../lib/api.js';
import { h } from '../../lib/dom.js';
import { formatDateTime } from '../../lib/format.js';
import { tr } from '../../lib/i18n.js';
import { navigate } from '../../lib/router.js';
import { openDialog } from '../../ui/dialog.js';
import { buildForm, field } from '../../ui/form.js';
import { pager } from '../../ui/pager.js';
import { emptyState } from '../../ui/states.js';
import { actionName, entityName, fieldName, formatValue } from './audit-text.js';
import { accountName, dataRow, dataTable, intro, pagedRegion } from './parts.js';

const FILTERS = ['actor', 'entity', 'date_from', 'date_to'];
const COLUMNS = [
  tr('admin.audit.when'), tr('admin.audit.who'), tr('admin.audit.action'),
  tr('admin.audit.entity'), tr('admin.audit.before'), tr('admin.audit.after'),
];
const PAGES = { task: '/backlog/tasks', person: '/people', proposal: '/proposals' };
const SHORT_ID = 8;
const LONG_TEXT = 200;
const DAY = /^\d{4}-\d\d-\d\d$/;
// The server knows four-digit years only, and a period ends with the day after the last.
const LAST_DAY = '9999-12-30';

const isUsable = ([name, value]) => value && (!name.startsWith('date_') || DAY.test(value));

const filtersOf = (query) =>
  Object.fromEntries(FILTERS.map((name) => [name, query.get(name)]).filter(isUsable));

// The calendar counts the days: one with a clock change does not last 24 hours.
function dayStart(day, shift = 0) {
  const [year, month, date] = day.split('-').map(Number);
  return new Date(year, month - 1, date + shift).toISOString();
}

const apiQuery = ({ date_from: from, date_to: to, ...filters }) => ({
  ...filters,
  ...(from && { created_from: dayStart(from) }),
  ...(to && { created_before: dayStart(to, 1) }),
});

function addressOf(filters, page = 1) {
  const query = new URLSearchParams(filters);
  if (page > 1) query.set('page', page);
  return `/admin/audit${query.size ? '?' : ''}${query}`;
}

const select = (name, label, everything, options, value = '') => field({
  label,
  control: h('select', { name, value }, h('option', { value: '' }, everything), options),
});

const dateInput = (name, label, value = '') =>
  field({ label, control: h('input', { type: 'date', name, value, max: LAST_DAY }) });

const filterForm = ({ accounts, entities }, filters, onApply = () => {}) => buildForm({
  fields: [
    select('actor', tr('admin.audit.user'), tr('admin.audit.all_users'),
      accounts.map((account) => h('option', { value: account.id }, accountName(account))), filters.actor),
    select('entity', tr('admin.audit.entity'), tr('admin.audit.all_entities'),
      entities.map((name) => h('option', { value: name }, () => entityName(name))), filters.entity),
    dateInput('date_from', tr('admin.audit.date_from'), filters.date_from),
    dateInput('date_to', tr('admin.audit.date_to'), filters.date_to),
  ],
  extraActions: Object.keys(filters).length > 0
    && h('a', { class: 'button', href: '/admin/audit', onclick: onApply }, tr('admin.audit.clear')),
  submit: tr('admin.audit.apply'),
  onSubmit: async (values) => {
    const next = Object.fromEntries(Object.entries(values).filter(([, value]) => value));
    if (next.date_from > next.date_to) throw new ApiError(422, { code: 'dates_reversed', field: 'date_to' });
    onApply();
    await navigate(addressOf(next));
  },
});

function entityCell({ entity, entity_id: id, entity_label: label, action }) {
  const name = [() => entityName(entity), ': ',
    label ?? h('span', { class: 'entity-id', title: id }, id.slice(0, SHORT_ID))];
  return PAGES[entity] && action !== 'delete' ? h('a', { href: `${PAGES[entity]}/${id}` }, name) : name;
}

function valueContent(name, value) {
  const text = () => formatValue(name, value);
  const { length } = text();
  if (length <= LONG_TEXT) return text;
  return h('details', null, h('summary', null, tr('admin.audit.long_text', { count: length })), h('p', null, text));
}

const valueList = (values) => values && Object.keys(values).length > 0
  && h('dl', { class: 'audit-values' }, Object.entries(values).map(([name, value]) =>
    h('div', null, h('dt', null, () => fieldName(name)), h('dd', null, valueContent(name, value)))));

const entryRow = (entry) => dataRow(COLUMNS, [
  h('time', { datetime: entry.created_at }, () => formatDateTime(entry.created_at)),
  entry.actor_name ?? h('span', { class: 'muted' }, tr('admin.audit.nobody')),
  () => actionName(entry.action),
  entityCell(entry),
  valueList(entry.before),
  valueList(entry.after),
]);

async function loadEntries(query, signal) {
  const filters = filtersOf(query);
  const page = await api.get('/admin/audit', { query: { ...apiQuery(filters), page: query.get('page') }, signal });
  if (!page.items.length) return [emptyState(tr('common.nothing_found'), tr('admin.audit.empty'))];
  return [
    h('p', { class: 'muted' }, tr('common.found', { count: page.total })),
    dataTable(tr('admin.tabs.audit'), COLUMNS, page.items.map(entryRow)),
    pager(page, (number) => addressOf(filters, number)) ?? '',
  ];
}

export async function tab({ query, signal }) {
  const journal = pagedRegion({ signal, label: tr('admin.tabs.audit'), load: loadEntries });
  const [accounts, entities] = await Promise.all([
    api.get('/admin/accounts', { signal }), api.get('/admin/audit/entities', { signal }), journal.show(query),
  ]);
  const options = { accounts, entities };
  const bar = h('div', { class: 'audit-bar' });

  // From 768px up the filters are always in sight, on a phone they open in a drawer.
  function drawBar(filters) {
    const count = Object.keys(filters).length;
    const openDrawer = () => openDialog({
      kind: 'drawer', title: tr('admin.audit.filters'), content: (close) => filterForm(options, filters, () => close()),
    });
    bar.replaceChildren(
      intro(tr('admin.audit.intro'),
        h('button', { type: 'button', class: 'button audit-filter-button', onclick: openDrawer },
          tr('admin.audit.filters'), count > 0 && ` (${count})`),
        h('a', { class: 'button', href: `/api/admin/audit.csv?${new URLSearchParams(apiQuery(filters))}`, download: true },
          tr('admin.audit.export'))),
      h('div', { class: 'audit-filters' }, filterForm(options, filters)));
  }

  drawBar(filtersOf(query));
  return {
    content: [bar, journal.element],
    update(next) {
      drawBar(filtersOf(next));
      return journal.update(next);
    },
  };
}
