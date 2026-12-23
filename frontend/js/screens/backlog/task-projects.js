// The projects of a task: their fields, which save themselves, adding and removing.
//
//   const section = projectsSection(card);    // `card` is described in task-view.js

import { api } from '../../lib/api.js';
import { h } from '../../lib/dom.js';
import { t, tr } from '../../lib/i18n.js';
import { confirmDialog } from '../../ui/dialog.js';
import { field, textField } from '../../ui/form.js';
import { createPicker, searchIn } from '../../ui/picker.js';
import { toast } from '../../ui/toast.js';
import { projectValue } from './conflict.js';
import { fillSelect, hasOption, saveItself, showFailure } from './saving-control.js';

// A year typed digit by digit makes a valid date of the year 2 first.
const FIRST_DATE = '1000-01-01';

function choice({ name, options }) {
  const control = h('select');
  fillSelect(control, 'task.no_value', options);
  return field({ label: name, control });
}

const PROJECT_FIELDS = {
  single_select: choice,
  iteration: choice,
  date: ({ name }) => field({ label: name, control: h('input', { type: 'date', min: FIRST_DATE }) }),
  number: ({ name }) => field({ label: name, control: h('input', { type: 'number', step: 'any', autocomplete: 'off' }) }),
  // The value goes in at once: textField marks imported Cyrillic only while it is built.
  text: ({ name }, value) => textField({ label: name, value }),
};

function toValue({ type }, text) {
  if (text === '') return null;
  return type === 'number' ? Number(text) : text;
}

function projectField(card, itemId, row) {
  const saved = () => String(projectValue(card.task, itemId, row.id) ?? '');
  const element = PROJECT_FIELDS[row.type](row, saved());
  const control = element.querySelector('input, select');
  const sync = saveItself(card, control, {
    name: () => row.name,
    saved,
    save: (text, seen) => card.saveProjectField({ itemId, field: row, value: toValue(row, text) }, seen),
  });

  function update(item) {
    // The option may be newer than the card.
    if (control.options && !hasOption(control, saved())) {
      fillSelect(control, 'task.no_value', item.fields.find(({ id }) => id === row.id)?.options ?? row.options);
    }
    sync();
  }
  return { element, update };
}

function projectItem(card, item) {
  const { title } = item.project;
  const isDraft = card.task.kind === 'draft';
  const fields = item.fields.map((row) => projectField(card, item.id, row));

  async function remove() {
    const isSure = await confirmDialog(isDraft
      ? { title: tr('task.delete_draft_title'), text: tr('task.delete_draft_text', { project: title }), action: tr('task.delete_draft') }
      : { title: tr('task.remove_title'), text: tr('task.remove_text', { project: title }), action: tr('task.remove_action') });
    if (!isSure) return;
    button.disabled = true;
    const request = () => api.delete(`/project-items/${item.id}`);
    try {
      await (isDraft ? card.remove(request) : card.change(request));
      toast(t(isDraft ? 'task.draft_deleted' : 'task.removed', { project: title }));
    } catch (error) {
      showFailure(error);
      button.disabled = false;
      button.focus();
    }
  }

  const button = h('button', {
    type: 'button',
    class: 'button button-small',
    'aria-label': isDraft ? null : tr('task.remove_named', { project: title }),
    onclick: remove,
  }, tr(isDraft ? 'task.delete_draft' : 'task.remove'));

  return {
    element: h('section', { class: 'task-project', 'aria-label': title },
      h('div', { class: 'task-field-head' }, h('h3', null, title), button),
      h('div', { class: 'task-project-fields' }, fields.map(({ element }) => element))),
    update: (fresh) => fields.forEach(({ update }) => update(fresh)),
  };
}

function projectPicker(card) {
  const picker = createPicker({ label: tr('task.add_to_project'), isSingle: true, search, onChange: add });

  async function search(text) {
    try {
      const { projects, organizations } = await card.loadFilters();
      const taken = card.task.project_items.map(({ project }) => project.id);
      const loginOf = (id) => organizations.find((row) => row.id === id)?.login;
      return searchIn(projects.filter(({ id }) => !taken.includes(id))
        .map((row) => ({ id: row.id, text: `${loginOf(row.organization_id)} / ${row.title}`, title: row.title })))(text);
    } catch (error) {
      showFailure(error);
      throw error;
    }
  }

  async function add([project]) {
    if (!project) return;
    try {
      await card.change(() => api.post(`/tasks/${card.task.id}/project-items`, { project_id: project.id }));
      toast(t('task.added', { project: project.title }));
    } catch (error) {
      showFailure(error);
    }
    picker.set([]);
  }
  return picker.element;
}

export function projectsSection(card) {
  const heading = h('h2', { tabindex: '-1' }, tr('task.projects'));
  const empty = h('p', { class: 'muted' }, tr('task.no_projects'));
  const list = h('div', { class: 'task-projects' });
  let shown = new Map();

  function draw({ project_items: items }) {
    const next = new Map(items.map((item) => [item.id, shown.get(item.id) ?? projectItem(card, item)]));
    const isSame = shown.size === next.size && [...next.keys()].every((id) => shown.has(id));
    shown = next;
    items.forEach((item) => shown.get(item.id).update(item));
    if (isSame) return;
    // The button that removed a project is disabled, so it has lost the focus already.
    const hadFocus = document.activeElement === document.body;
    list.replaceChildren(...[...shown.values()].map(({ element }) => element));
    empty.hidden = shown.size > 0;
    if (hadFocus) heading.focus();
  }

  draw(card.task);
  card.onUpdate(draw);
  return h('section', { class: 'task-section' }, heading, empty, list,
    card.task.kind === 'issue' && projectPicker(card));
}
