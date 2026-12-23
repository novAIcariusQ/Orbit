// Saving a task that may have changed in GitHub meanwhile.
//
//   const { outcome, task } = await saveTask(task, { title: 'New', labels: [...] }, seen);
//   const { outcome, task } = await saveProjectField(task, { itemId, field, value }, seen);
//
// `changes` look like the task itself, with whole labels and people instead of ids,
// so both versions can stand side by side. Outcomes: 'saved'; 'dropped' when the user
// kept the version from GitHub; 'undecided' when the question was closed unanswered.
// `seen` is the task as it was when the user started to edit.

import { api } from '../../lib/api.js';
import { h, uniqueId } from '../../lib/dom.js';
import { formatDate } from '../../lib/format.js';
import { getLocale, t, tr } from '../../lib/i18n.js';
import { openDialog } from '../../ui/dialog.js';

const PLATFORM_LABEL = 'assignee:';

// The platform makes a label for everyone without GitHub. It follows the assignees.
export const isPlatformLabel = ({ name }) => name.startsWith(PLATFORM_LABEL);
export const ownLabels = ({ labels }) => labels.filter((label) => !isPlatformLabel(label));

const names = (items) => items.map(({ name }) => name).join('\n');
const ids = (items) => items.map(({ id }) => id);

const FIELDS = {
  title: { label: tr('task.title'), show: (task) => task.title, send: (title) => ({ title }) },
  body: { label: tr('task.description'), show: (task) => task.body, send: (body) => ({ body }) },
  state: {
    label: tr('task.history.fields.state'),
    show: (task) => t(`backlog.state.${task.state}`),
    send: (state) => ({ state }),
  },
  labels: { label: tr('task.labels'), show: (task) => names(ownLabels(task)), send: (labels) => ({ label_ids: ids(labels) }) },
  assignees: { label: tr('task.assignees'), show: (task) => names(task.assignees), send: (people) => ({ assignee_ids: ids(people) }) },
  milestone: {
    label: tr('task.milestone'),
    show: (task) => task.milestone?.title ?? '',
    send: (milestone) => ({ milestone_id: milestone?.id ?? null }),
  },
};

const toPayload = (changes) =>
  Object.assign({}, ...Object.entries(changes).map(([name, value]) => FIELDS[name].send(value)));

const findItem = (task, itemId) => task.project_items.find(({ id }) => id === itemId);

export const projectValue = (task, itemId, fieldId) => findItem(task, itemId)?.values[fieldId] ?? null;

const optionName = (id, options) => options.find((option) => option.id === id)?.name ?? id;

const PROJECT_VALUES = {
  single_select: optionName,
  iteration: optionName,
  date: formatDate,
  // Every digit: two different numbers must not look the same.
  number: (value) => value.toLocaleString(getLocale(), { maximumFractionDigits: 20 }),
  text: (value) => value,
};

const projectField = (itemId, field) => ({
  label: () => field.name,
  show(task) {
    const value = projectValue(task, itemId, field.id);
    if (value === null) return '';
    // The options may have changed in GitHub too, so both the fresh and the known count.
    const fresh = findItem(task, itemId).fields.find(({ id }) => id === field.id);
    return PROJECT_VALUES[field.type](value, [...fresh.options, ...field.options]);
  },
});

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

const comparison = ({ label, show }, current, mine) => h('section', { class: 'versions' },
  h('h3', null, label),
  version(tr('task.conflict.github'), show(current), show(mine)),
  version(tr('task.conflict.mine'), show(mine), show(current)));

const isSameIn = (fields, one, other) => fields.every(({ show }) => show(one) === show(other));

const changedElsewhere = (before, current, fields) => Object.values(FIELDS)
  .filter((field) => !fields.includes(field) && !isSameIn([field], before, current))
  .map(({ label }) => label());

function askWhichVersion(before, current, mine, fields) {
  const elsewhere = changedElsewhere(before, current, fields);
  return openDialog({
    title: tr('task.conflict.title'),
    kind: 'dialog-wide',
    content: (close) => [
      h('p', null, tr('task.conflict.text', { title: before.title })),
      elsewhere.length > 0 && h('p', null, tr('task.conflict.also', { fields: elsewhere.join(', ') })),
      fields.map((field) => comparison(field, current, mine)),
      fields.includes(FIELDS.body) && h('p', { class: 'field-hint' }, tr('task.conflict.marked')),
      h('div', { class: 'actions' },
        h('button', { type: 'button', class: 'button', onclick: () => close('dropped') }, tr('task.conflict.keep')),
        h('button', { type: 'button', class: 'button button-primary', onclick: () => close('apply') }, tr('task.conflict.apply'))),
    ],
  });
}

// `fields` are what the change touches, `onTop` lays it over a version of the task, and
// `send` saves it over that version and resolves with the fresh task.
async function save(task, seen, { fields, onTop, send }) {
  // Another field saved while a form was open is no conflict for the form.
  let current = isSameIn(fields, seen, task) ? task : seen;
  for (;;) {
    try {
      return { outcome: 'saved', task: await send(current) };
    } catch (error) {
      if (error.code !== 'conflict') throw error;
      current = error.payload.current;
    }
    const answer = await askWhichVersion(seen, current, onTop(current), fields);
    if (answer !== 'apply') return { outcome: answer ?? 'undecided', task: current };
  }
}

export const saveTask = (task, changes, seen = task) => save(task, seen, {
  fields: Object.keys(changes).map((name) => FIELDS[name]),
  onTop: (current) => ({ ...current, ...changes }),
  send: (current) => api.patch(`/tasks/${task.id}`, {
    ...toPayload(changes), expected_updated_at: current.updated_at,
  }),
});

const withItem = (task, item) => ({
  ...task, project_items: task.project_items.map((other) => (other.id === item.id ? item : other)),
});

export const saveProjectField = (task, { itemId, field, value }, seen = task) => save(task, seen, {
  fields: [projectField(itemId, field)],
  onTop(current) {
    const item = findItem(current, itemId);
    return withItem(current, { ...item, values: { ...item.values, [field.id]: value } });
  },
  async send(current) {
    const item = await api.patch(`/project-items/${itemId}`, {
      field_id: field.id, value, expected_value: projectValue(current, itemId, field.id),
    });
    // The change is saved by now, so a failure here must not look like its failure.
    return api.get(`/tasks/${task.id}`).catch(() => withItem(current, item));
  },
});
