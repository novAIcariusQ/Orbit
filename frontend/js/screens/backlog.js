// The task list and the open task: beside the list on wide screens, a page of its own
// on narrow ones, where the list is not even loaded.

import { api, errorText } from '../lib/api.js';
import { h } from '../lib/dom.js';
import { t, tr } from '../lib/i18n.js';
import { currentAddress, currentQuery, navigate, reload } from '../lib/router.js';
import { announce } from '../ui/announcer.js';
import { pager } from '../ui/pager.js';
import { emptyState, errorState, isMissing, loadingState } from '../ui/states.js';
import { createFilters, FILTER_NAMES, isFiltered, withoutFilters } from './backlog/filters.js';
import { backlogAddress, createSortSelect, taskRow, taskTable, viewSwitch } from './backlog/task-list.js';

const PARAMETERS = [...FILTER_NAMES, 'sort', 'order', 'page'];
const wide = matchMedia('(width >= 1024px)');

// A task outlives its screen when the window crosses the breakpoint: a comment typed
// before the tablet was turned must still be there afterwards.
let carried = null;

function openTask(id) {
  const controller = new AbortController();
  const task = {
    id,
    view: null,
    onChange: () => {},
    release() {
      if (task === carried) return;
      controller.abort();
      task.view?.destroy();
    },
  };
  task.ready = (async () => {
    const { createTaskView } = await import('./backlog/task-view.js');
    task.view = await createTaskView({
      taskId: id, signal: controller.signal, onChange: (saved) => task.onChange(saved),
    });
    if (controller.signal.aborted) task.view.destroy();
  })();
  return task;
}

function takeTask(id) {
  const task = carried?.id === id ? carried : openTask(id);
  carried = null;
  return task;
}

const followBreakpoint = (openedTask, signal) => wide.addEventListener('change', () => {
  carried = openedTask();
  if (carried) reload();
}, { signal });

async function taskPage({ params, query, signal }) {
  const task = takeTask(params.id);
  signal.addEventListener('abort', task.release);
  await task.ready;
  followBreakpoint(() => task, signal);
  return {
    title: () => task.view.title(),
    content: h('div', { class: 'task-page' },
      h('a', { class: 'button', href: backlogAddress(query) }, tr('backlog.back')), task.view.element),
  };
}

function createTaskPanel({ onChange, onClose }) {
  let task = null;
  const heading = h('h2');
  const body = h('div', { class: 'task-panel-body' });
  const element = h('aside', { class: 'task-panel', tabindex: '-1', hidden: true, 'aria-label': tr('backlog.task') },
    h('header', { class: 'task-panel-header' }, heading,
      h('button', { type: 'button', class: 'icon-button', 'aria-label': tr('common.close'), onclick: onClose }, '\u00d7')),
    body);

  async function show(id) {
    task?.release();
    task = id ? takeTask(id) : null;
    element.hidden = !task;
    if (!task) return;
    const mine = task;
    heading.replaceChildren();
    body.replaceChildren(loadingState());
    element.scrollTop = 0;
    let title;
    let content;
    try {
      await mine.ready;
      title = () => mine.view.title();
      content = mine.view.element;
    } catch (error) {
      title = tr(isMissing(error) ? 'errors.missing_title' : 'errors.title');
      content = errorState(error, () => show(id));
    }
    if (mine !== task) return;
    mine.onChange = onChange;
    heading.append(h('span', null, title));
    body.replaceChildren(content);
  }

  return { element, show, get task() { return task; } };
}

const load = (query, signal) => api.get('/tasks', {
  query: Object.fromEntries(PARAMETERS.map((name) => [name, query.getAll(name)])), signal,
});

function pageAddress(query, number) {
  const next = new URLSearchParams(query);
  next.set('page', number);
  return backlogAddress(next);
}

function noTasks(query) {
  if (!isFiltered(query)) return emptyState(tr('backlog.list.empty_title'), tr('backlog.list.empty_text'));
  return emptyState(tr('backlog.list.none_title'), tr('backlog.list.none_text'),
    h('a', { class: 'button', href: backlogAddress(withoutFilters(query)) }, tr('backlog.filters.clear')));
}

async function listPage({ params, query, signal }) {
  let shown = query;
  let loads = 0;

  const count = h('p', { class: 'muted', tabindex: '-1' });
  const results = h('div', { class: 'backlog-results' });
  const rowOf = (id) => results.querySelector(`[data-task="${id}"]`);

  const panel = createTaskPanel({
    onClose: () => navigate(backlogAddress(currentQuery())),
    onChange: (task) => {
      rowOf(task.id)?.replaceWith(taskRow(task, shown));
      markOpenTask();
    },
  });
  signal.addEventListener('abort', () => panel.show(null));
  panel.show(params.id);
  const [filters, first] = await Promise.all([api.get('/backlog/filters', { signal }), load(query, signal)]);

  // The open task stays open: a new filter is no reason to close it.
  async function open(next, options) {
    if (signal.aborted) return;
    const before = currentAddress();
    await navigate(backlogAddress(next, panel.task?.id), options);
    // The user chose to stay with unsaved text: the controls go back too.
    if (currentAddress() === before) syncControls(shown);
  }

  function change(changes) {
    const next = currentQuery();
    for (const [name, value] of Object.entries({ ...changes, page: null })) {
      next.delete(name);
      for (const item of [value ?? []].flat()) if (item) next.append(name, item);
    }
    open(next, { replace: 'q' in changes });
  }

  const sort = createSortSelect(change);
  const bar = createFilters({
    filters, onChange: change, onClear: () => open(withoutFilters(currentQuery())),
  });

  function syncControls(next) {
    sort.sync(next);
    bar.sync(next);
  }

  function markOpenTask() {
    results.querySelector('[aria-current]')?.removeAttribute('aria-current');
    rowOf(panel.task?.id)?.querySelector('a').setAttribute('aria-current', 'true');
  }

  function draw(page) {
    const { sort: sortedBy } = document.activeElement.dataset;
    count.replaceChildren(h('span', null, tr('backlog.list.count', { count: page.total })));
    results.replaceChildren(...[
      page.items.length ? taskTable(page.items, shown, change) : noTasks(shown),
      pager(page, (number) => pageAddress(shown, number)),
    ].filter(Boolean));
    markOpenTask();
    if (sortedBy) results.querySelector(`[data-sort="${sortedBy}"]`)?.focus();
  }

  async function refresh(next) {
    const mine = (loads += 1);
    shown = next;
    syncControls(next);
    results.setAttribute('aria-busy', 'true');
    let message;
    try {
      const page = await load(next, signal);
      if (mine !== loads) return;
      draw(page);
      message = t('backlog.list.count', { count: page.total });
    } catch (error) {
      if (mine !== loads || error.name === 'AbortError') return;
      count.replaceChildren();
      results.replaceChildren(errorState(error, () => refresh(next)));
      message = errorText(error);
    }
    results.removeAttribute('aria-busy');
    if (document.activeElement === document.body) {
      // The link that was pressed is gone: go on from the top of the new page.
      count.scrollIntoView({ block: 'nearest' });
      count.focus({ preventScroll: true });
    } else announce(message);
  }

  function showTask(id) {
    const closed = panel.task?.id;
    if (id === closed) return;
    panel.show(id);
    markOpenTask();
    if (id) panel.element.focus({ preventScroll: true });
    else (rowOf(closed)?.querySelector('a') ?? count).focus();
  }

  async function update({ params: { id }, query: next }) {
    if (id && !wide.matches) return false;
    showTask(id);
    if (String(next) !== String(shown)) await refresh(next);
    return true;
  }

  addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || event.defaultPrevented || !panel.task) return;
    // Esc belongs to an open dialog or menu first, and clears the search.
    if (document.querySelector('dialog[open], .menu:popover-open') || bar.element.contains(event.target)) return;
    // Otherwise the same key press closes the question about unsaved text.
    event.preventDefault();
    navigate(backlogAddress(currentQuery()));
  }, { signal });
  followBreakpoint(() => panel.task, signal);

  draw(first);
  syncControls(query);

  return {
    title: tr('nav.backlog'),
    actions: [
      viewSwitch('list'),
      h('a', { class: 'button button-primary', href: '/backlog/new' }, tr('backlog.new_task')),
    ],
    content: h('div', { class: 'backlog' }, bar.element,
      h('div', { class: 'backlog-columns' },
        h('div', { class: 'backlog-list' }, h('div', { class: 'backlog-toolbar' }, count, sort.element), results),
        panel.element)),
    update,
  };
}

export const screen = (context) =>
  (context.params.id && !wide.matches ? taskPage(context) : listPage(context));
