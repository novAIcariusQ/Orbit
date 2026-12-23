// One task: its text, fields, comments and history. The caller shows the title.
//
//   const view = await createTaskView({ taskId, signal, onChange: (task) => {} });
//   view.title(), view.element, view.destroy()

import { api } from '../../lib/api.js';
import { h, refreshLiveValues } from '../../lib/dom.js';
import { t, tr } from '../../lib/i18n.js';
import { renderMarkdown } from '../../lib/markdown.js';
import { currentQuery, navigate, reload, setLeaveGuard } from '../../lib/router.js';
import { timeElement } from '../../lib/time.js';
import { confirmLeaving } from '../../ui/dialog.js';
import { buildForm, readForm, textField } from '../../ui/form.js';
import { toast } from '../../ui/toast.js';
import { moveSaved } from '../board/mover.js';
import { saveProjectField, saveTask } from './conflict.js';
import { showFailure } from './saving-control.js';
import { openShareDialog } from './share-links.js';
import { createComments, createHistory } from './task-comments.js';
import { createTaskFields } from './task-fields.js';
import { markdownField } from '../../ui/markdown-field.js';
import { backlogAddress, stateBadge } from './task-list.js';

const TITLE_MAX = 256;

// One request for all who ask; a failed one may be repeated.
function once(load) {
  let answer = null;
  return () => {
    answer ??= load().catch((error) => { answer = null; throw error; });
    return answer;
  };
}

// What the parts of the view share: the task as the server knows it, and every way to
// change it. Changes wait for each other, because each needs the `updated_at` that the
// one before it left behind.
function createCard(task, { signal, onChange }) {
  const listeners = [];
  const unsaved = new Set();
  let queue = Promise.resolve();
  let releaseGuard = () => {};

  function show(fresh) {
    card.task = fresh;
    listeners.forEach((listener) => listener(fresh));
    refreshLiveValues();
    onChange(fresh);
  }

  function inTurn(action) {
    const done = queue.then(action);
    queue = done.catch(() => {});
    return done;
  }

  // See conflict.js for the outcomes.
  const settle = (save) => inTurn(async () => {
    const { outcome, task: fresh } = await save(card.task);
    if (outcome !== 'undecided') show(fresh);
    if (outcome === 'dropped') toast(t('task.conflict.kept'));
    return outcome;
  });

  const card = {
    task,
    signal,
    onUpdate: (listener) => listeners.push(listener),
    loadOptions: once(() => api.get(`/repositories/${task.repository.id}/options`, { signal })),
    loadFilters: once(() => api.get('/backlog/filters', { signal })),

    // `seen` is the task an open form or a changed control started from.
    save: (changes, seen) => settle((current) => saveTask(current, changes, seen)),
    saveProjectField: (change, seen) => settle((current) => saveProjectField(current, change, seen)),

    // For requests that change the task but do not answer with it.
    change: (request) => inTurn(async () => {
      const answer = await request();
      // The change is saved by now, so a failure here must not look like its failure.
      await api.get(`/tasks/${task.id}`).then(show, showFailure);
      return answer;
    }),

    async remove(request) {
      await inTurn(request);
      if (signal.aborted) return; // the user has gone on to another page or task
      card.forgetUnsaved();
      await navigate(backlogAddress(currentQuery()), { replace: true });
      await reload();
    },

    setUnsaved(part, isUnsaved) {
      unsaved[isUnsaved ? 'add' : 'delete'](part);
      releaseGuard();
      if (unsaved.size) releaseGuard = setLeaveGuard(confirmLeaving);
    },

    forgetUnsaved() {
      unsaved.clear();
      releaseGuard();
    },
  };
  return card;
}

const taskPlace = ({ organization, repository, number }) =>
  (repository ? `${organization.login}/${repository.name} #${number}` : organization.login);

const summary = (task) => h('div', { class: 'task-summary' },
  h('p', { class: 'task-marks' },
    task.kind === 'draft' ? h('span', { class: 'badge badge-faint' }, tr('task.draft')) : stateBadge(task),
    h('span', null, taskPlace(task))),
  h('p', { class: 'muted' },
    task.author && [tr('task.author', { name: task.author }), ' \u00b7 '],
    tr('task.created'), ' ', timeElement(task.created_at), ' \u00b7 ',
    tr('task.updated'), ' ', timeElement(task.updated_at)));

function stateButton(card) {
  const isOpen = () => card.task.state === 'open';

  async function toggle() {
    button.disabled = true;
    try {
      const outcome = await card.save({ state: isOpen() ? 'closed' : 'open' });
      if (outcome === 'saved') toast(t(isOpen() ? 'task.reopened' : 'task.closed'));
    } catch (error) {
      showFailure(error);
    }
    button.disabled = false;
    if (document.activeElement === document.body) button.focus();
  }

  const button = h('button', { type: 'button', class: 'button', onclick: toggle },
    () => t(isOpen() ? 'task.close' : 'task.reopen'));
  return button;
}

function header(card) {
  const { task } = card;
  let marks = summary(task);
  card.onUpdate((fresh) => {
    const next = summary(fresh);
    marks.replaceWith(next);
    marks = next;
  });
  return h('header', { class: 'task-top' }, marks,
    task.kind === 'issue' && h('div', { class: 'actions' },
      stateButton(card),
      h('button', { type: 'button', class: 'button', onclick: () => openShareDialog(card.task) }, tr('task.share.open')),
      task.github_url && h('a', { class: 'button', href: task.github_url, target: '_blank', rel: 'noopener noreferrer' },
        tr('task.open_in_github'), h('span', { 'aria-hidden': 'true' }, '\u2197'))));
}

function textForm(card, close) {
  const seen = card.task;
  const form = buildForm({
    fields: [
      textField({ name: 'title', label: tr('task.title'), required: true, maxlength: TITLE_MAX, value: seen.title }),
      markdownField({
        name: 'body', label: tr('task.description'), hint: tr('task.body_hint'), rows: 12, value: seen.body,
      }),
    ],
    extraActions: h('button', { type: 'button', class: 'button', onclick: cancel }, tr('common.cancel')),
    submit: tr('task.save_text'),
    onSubmit: save,
  });
  // Not `seen` itself: a text area turns the line ends of GitHub into its own.
  const before = readForm(form);
  const changesIn = (values) => Object.fromEntries(Object.entries(values)
    .filter(([name, value]) => value !== before[name])
    .map(([name, value]) => [name, value ?? '']));
  const isChanged = () => Object.keys(changesIn(readForm(form))).length > 0;

  async function save(values) {
    const changes = changesIn(values);
    if (!Object.keys(changes).length) {
      toast(t('task.nothing_changed'));
      close();
      return;
    }
    const outcome = await card.save(changes, seen);
    if (outcome === 'undecided') return;
    if (outcome === 'saved') toast(t('task.text_saved'));
    close();
  }

  async function cancel() {
    if (!isChanged() || await confirmLeaving()) close();
  }

  form.addEventListener('input', () => card.setUnsaved('text', isChanged()));
  return form;
}

function textSection(card) {
  const edit = h('button', {
    type: 'button', class: 'button button-small', 'aria-label': tr('task.edit_text'), onclick: open,
  }, tr('task.edit'));
  const head = h('div', { class: 'task-field-head' }, h('h2', null, tr('task.description')), edit);
  const section = h('section', { class: 'task-section task-text' });
  let isEditing = false;

  function read() {
    section.replaceChildren(head, card.task.body
      ? renderMarkdown(card.task.body)
      : h('p', { class: 'muted' }, tr('task.no_description')));
  }

  function open() {
    isEditing = true;
    const form = textForm(card, close);
    section.replaceChildren(form);
    form.elements.namedItem('title').focus();
  }

  function close() {
    isEditing = false;
    card.setUnsaved('text', false);
    read();
    edit.focus();
  }

  read();
  card.onUpdate(() => { if (!isEditing) read(); });
  return section;
}

export async function createTaskView({ taskId, signal, onChange = () => {} }) {
  await moveSaved(taskId);
  const card = createCard(await api.get(`/tasks/${taskId}`, { signal }), { signal, onChange });
  const fields = createTaskFields(card);
  return {
    title: () => card.task.title,
    element: h('article', { class: 'task-card' },
      h('div', { class: 'task-layout' },
        header(card),
        textSection(card),
        fields.element,
        h('div', { class: 'task-talk' },
          card.task.kind === 'issue' && createComments(card), createHistory(card)))),
    destroy() {
      fields.destroy();
      card.forgetUnsaved();
    },
  };
}
