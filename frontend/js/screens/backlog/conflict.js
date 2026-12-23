// Saving a task that may have changed in GitHub meanwhile.
//
//   const { outcome, task } = await saveTask(task, { title: 'New', labels: [...] }, seen);
//
// `changes` look like the task itself, with whole labels and people instead of ids,
// so both versions can stand side by side. Outcomes: 'saved'; 'dropped' when the user
// kept the version from GitHub; 'undecided' when the question was closed unanswered.
// `seen` is the task as it was when the user started to edit.

import { api } from '../../lib/api.js';
import { h, uniqueId } from '../../lib/dom.js';
import { t, tr } from '../../lib/i18n.js';
import { openDialog } from '../../ui/dialog.js';

const PLATFORM_LABEL = 'assignee:';

// The platform makes a label for everyone without GitHub. It follows the assignees.
export const isPlatformLabel = ({ name }) => name.startsWith(PLATFORM_LABEL);
export const ownLabels = ({ labels }) => labels.filter((label) => !isPlatformLabel(label));

const names = (items) => items.map(({ name }) => name).join('\n');
const ids = (items) => items.map(({ id }) => id);

const FIELDS = {
  title: { text: 'task.title', show: (task) => task.title, send: (title) => ({ title }) },
  body: { text: 'task.description', show: (task) => task.body, send: (body) => ({ body }) },
  state: {
    text: 'task.history.fields.state',
    show: (task) => t(`backlog.state.${task.state}`),
    send: (state) => ({ state }),
  },
  labels: { text: 'task.labels', show: (task) => names(ownLabels(task)), send: (labels) => ({ label_ids: ids(labels) }) },
  assignees: { text: 'task.assignees', show: (task) => names(task.assignees), send: (people) => ({ assignee_ids: ids(people) }) },
  milestone: {
    text: 'task.milestone',
    show: (task) => task.milestone?.title ?? '',
    send: (milestone) => ({ milestone_id: milestone?.id ?? null }),
  },
};

const toPayload = (changes) =>
  Object.assign({}, ...Object.entries(changes).map(([name, value]) => FIELDS[name].send(value)));

function versionText(text, other) {
  if (!text) return h('span', { class: 'muted' }, tr('task.conflict.empty'));
  if (!`${text}${other}`.includes('\n')) return text;
  const known = new Set(other.split('\n'));
  return text.split('\n').map((line) => [line && !known.has(line) ? h('mark', null, line) : line, '\n']);
}

function version(title, text, other) {
  const id = uniqueId('version');
  return h('div', { class: 'version' },
    h('p', { class: 'label', id }, title),
    h('div', { class: 'version-text', role: 'group', 'aria-labelledby': id, tabindex: '0' }, versionText(text, other)));
}

function comparison(name, current, mine) {
  const { text, show } = FIELDS[name];
  return h('section', { class: 'versions' },
    h('h3', null, tr(text)),
    version(tr('task.conflict.github'), show(current), show(mine)),
    version(tr('task.conflict.mine'), show(mine), show(current)));
}

const changedElsewhere = (before, current, changes) => Object.keys(FIELDS)
  .filter((name) => !(name in changes) && FIELDS[name].show(before) !== FIELDS[name].show(current))
  .map((name) => t(FIELDS[name].text));

function askWhichVersion(before, current, changes) {
  const elsewhere = changedElsewhere(before, current, changes);
  return openDialog({
    title: tr('task.conflict.title'),
    kind: 'dialog-wide',
    content: (close) => [
      h('p', null, tr('task.conflict.text', { title: before.title })),
      elsewhere.length > 0 && h('p', null, tr('task.conflict.also', { fields: elsewhere.join(', ') })),
      Object.keys(changes).map((name) => comparison(name, current, { ...current, ...changes })),
      'body' in changes && h('p', { class: 'field-hint' }, tr('task.conflict.marked')),
      h('div', { class: 'actions' },
        h('button', { type: 'button', class: 'button', onclick: () => close('dropped') }, tr('task.conflict.keep')),
        h('button', { type: 'button', class: 'button button-primary', onclick: () => close('apply') }, tr('task.conflict.apply'))),
    ],
  });
}

// Another field saved while a form was open is no conflict for the form.
const isSameIn = (fields, one, other) => fields.every((name) => FIELDS[name].show(one) === FIELDS[name].show(other));

export async function saveTask(task, changes, seen = task) {
  let current = isSameIn(Object.keys(changes), seen, task) ? task : seen;
  for (;;) {
    try {
      const saved = await api.patch(`/tasks/${task.id}`, {
        ...toPayload(changes), expected_updated_at: current.updated_at,
      });
      return { outcome: 'saved', task: saved };
    } catch (error) {
      if (error.code !== 'conflict') throw error;
      current = error.payload.current;
    }
    const answer = await askWhichVersion(seen, current, changes);
    if (answer !== 'apply') return { outcome: answer ?? 'undecided', task: current };
  }
}
