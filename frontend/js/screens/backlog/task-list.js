// The backlog as a table, and the marks of a task that other screens show too.

import { h } from '../../lib/dom.js';
import { tr } from '../../lib/i18n.js';
import { timeElement } from '../../lib/time.js';

export const stateBadge = ({ state }) =>
  h('span', { class: state === 'closed' ? 'badge badge-solid' : 'badge' }, tr(`backlog.state.${state}`));

export const labelBadges = ({ labels }) =>
  labels.map((label) => h('span', { class: 'badge badge-faint' }, label.name));

const VIEWS = { list: '/backlog', board: '/backlog/board' };

// `current` is 'list' or 'board'.
export const viewSwitch = (current) =>
  h('nav', { class: 'switch', 'aria-label': tr('backlog.view.label') }, Object.entries(VIEWS).map(([view, href]) =>
    h('a', { class: 'button', href, 'aria-current': view === current ? 'page' : null }, tr(`backlog.view.${view}`))));

// The list and the task beside it share one query.
export function backlogAddress(query, taskId) {
  const path = taskId ? `/backlog/tasks/${taskId}` : '/backlog';
  return query.size ? `${path}?${query}` : path;
}

const COLUMNS = ['title', 'status', 'labels', 'assignees', 'milestone', 'updated'];
// What the API can sort by, with the order people expect first.
const FIRST_ORDER = { updated: 'desc', created: 'desc', title: 'asc', number: 'desc' };
const OPPOSITE = { asc: 'desc', desc: 'asc' };

const sortOf = (query) => ({ sort: query.get('sort') ?? 'updated', order: query.get('order') ?? 'desc' });

// Cards have no headings to click, and two of the orders have no column.
// `onSort({ sort, order })` is called with the new sorting.
export function createSortSelect(onSort) {
  const values = Object.entries(FIRST_ORDER).flatMap(([name, first]) => [`${name}-${first}`, `${name}-${OPPOSITE[first]}`]);
  const select = h('select', {
    onchange: () => {
      const [sort, order] = select.value.split('-');
      onSort({ sort, order });
    },
  }, values.map((value) => h('option', { value }, tr(`backlog.sorts.${value}`))));
  return {
    element: h('label', { class: 'backlog-sort' }, h('span', null, tr('backlog.list.sort')), select),
    sync(query) {
      const { sort, order } = sortOf(query);
      select.value = `${sort}-${order}`;
    },
  };
}

function columnHeading(name, query, onSort) {
  const text = tr(`backlog.list.${name}`);
  if (!(name in FIRST_ORDER)) return h('th', { scope: 'col', class: `task-${name}` }, text);
  const { sort, order } = sortOf(query);
  const isSorted = sort === name;
  return h('th', {
    scope: 'col', class: `task-${name}`, 'aria-sort': isSorted ? `${order}ending` : 'none',
  }, h('button', {
    type: 'button',
    class: 'sort-button',
    dataset: { sort: name },
    onclick: () => onSort({ sort: name, order: isSorted ? OPPOSITE[order] : FIRST_ORDER[name] }),
  }, text));
}

const place = ({ repository, organization, number }) =>
  (repository ? `${organization.login}/${repository.name} #${number}` : organization.login);

export function taskRow(task, query) {
  const cell = (name, ...content) => h('td', { class: `task-${name}`, 'data-label': tr(`backlog.list.${name}`) }, content);
  return h('tr', { dataset: { task: task.id } },
    h('td', { class: 'task-title' },
      h('a', { href: backlogAddress(query, task.id) }, task.title),
      h('p', { class: 'task-place' }, place(task),
        task.kind === 'draft' && h('span', { class: 'badge badge-faint' }, tr('backlog.list.draft')))),
    cell('status',
      task.state === 'closed' && stateBadge(task), task.status && h('span', { class: 'badge' }, task.status)),
    cell('labels', labelBadges(task)),
    cell('assignees', task.assignees.map((person) => person.name).join(', ') || null),
    cell('milestone', task.milestone?.title),
    cell('updated', timeElement(task.updated_at)));
}

export const taskTable = (tasks, query, onSort) =>
  h('table', { class: 'table task-table' },
    h('caption', { class: 'visually-hidden' }, tr('nav.backlog')),
    h('thead', null, h('tr', null, COLUMNS.map((name) => columnHeading(name, query, onSort)))),
    h('tbody', null, tasks.map((task) => taskRow(task, query))));
