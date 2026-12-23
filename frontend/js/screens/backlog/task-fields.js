// The fields of a task that save themselves: labels, assignees, milestone, projects.
//
//   const fields = createTaskFields(card);    // `card` is described in task-view.js
//   fields.element, fields.destroy()

import { api, errorText } from '../../lib/api.js';
import { debounce, h } from '../../lib/dom.js';
import { t, tr } from '../../lib/i18n.js';
import { confirmDialog } from '../../ui/dialog.js';
import { field, textField } from '../../ui/form.js';
import { avatar, personPicker } from '../../ui/people.js';
import { createPicker, searchIn } from '../../ui/picker.js';
import { toast } from '../../ui/toast.js';
import { isPlatformLabel, ownLabels } from './conflict.js';
import { labelBadges } from './task-list.js';

const STEP_PAUSE = 600;
// A year typed digit by digit makes a valid date of the year 2 first.
const FIRST_DATE = '1000-01-01';

export const showFailure = (error) => toast(errorText(error), { isError: true });

// Arrow keys change a select, a date or a number step by step, with an event for every
// step, so the control saves where the user stops or when they leave it.
function saveItself(control, { name, saved, save }) {
  let known;
  let running = 0;

  function sync() {
    if (running) return;
    const isUntouched = known === undefined || control.value === known;
    known = saved();
    if (!isUntouched) return;
    control.value = known;
    // A select has no such value when the option was deleted in GitHub.
    known = control.value;
  }

  async function commit() {
    const { value } = control;
    if (value === known || !control.validity.valid) return;
    known = value;
    running += 1;
    control.setAttribute('aria-busy', 'true');
    try {
      if (await save(value) !== false) toast(t('task.saved', { field: name() }));
    } catch (error) {
      showFailure(error);
    }
    running -= 1;
    if (!running) control.removeAttribute('aria-busy');
    sync();
  }

  function leave() {
    const { badInput, rangeUnderflow } = control.validity;
    if (!badInput && !rangeUnderflow) {
      commit();
      return;
    }
    control.value = known;
    toast(t('task.not_saved', { field: name() }), { isError: true });
  }

  control.addEventListener('change', debounce(commit, STEP_PAUSE));
  control.addEventListener('blur', leave);
  sync();
  return sync;
}

const isSameChoice = (some, others) =>
  some.length === others.length && some.every(({ id }) => others.some((other) => other.id === id));

// Text until "Edit". The whole choice is saved once: with "Done" or on leaving the field.
function choiceField(card, { name, value, current, createChoice }) {
  const label = tr(`task.${name}`);
  const values = h('div', { class: 'task-values' }, value(card.task));
  const edit = h('button', {
    type: 'button', class: 'button button-small', 'aria-label': () => t('task.edit_field', { field: label() }), onclick: open,
  }, tr('task.edit'));
  const reading = h('div', { class: 'field' },
    h('div', { class: 'task-field-head' }, h('p', { class: 'label' }, label), edit), values);
  const element = h('div', { onfocusout: onFocusOut, onkeydown: onKeyDown }, reading);
  let editing = null;

  async function open() {
    edit.disabled = true;
    try {
      const picker = await createChoice(label);
      editing = { picker, seen: card.task };
      element.replaceChildren(h('div', { class: 'task-choice' }, picker.element,
        h('button', { type: 'button', class: 'button button-small', onclick: finish }, tr('task.done'))));
      picker.element.querySelector('input').focus();
    } catch (error) {
      showFailure(error);
    }
    edit.disabled = false;
    if (!editing) edit.focus();
  }

  function close() {
    const hadFocus = element.contains(document.activeElement);
    editing = null;
    element.replaceChildren(reading);
    if (hadFocus) edit.focus();
  }

  async function finish() {
    if (!editing || editing.isSaving) return;
    const { picker, seen } = editing;
    const chosen = picker.items.map(({ id, text }) => ({ id, name: text }));
    if (!isSameChoice(chosen, current(card.task))) {
      editing.isSaving = true;
      picker.element.inert = true;
      element.setAttribute('aria-busy', 'true');
      try {
        if (await card.save({ [name]: chosen }, seen) === 'saved') toast(t('task.saved', { field: label() }));
      } catch (error) {
        showFailure(error);
      }
      element.removeAttribute('aria-busy');
    }
    close();
  }

  // Removing a chip redraws the list and drops the focus for a moment, so look later.
  function onFocusOut() {
    setTimeout(() => { if (!element.contains(document.activeElement)) finish(); });
  }

  function onKeyDown(event) {
    if (event.key !== 'Escape' || !editing || editing.isSaving) return;
    event.preventDefault();
    close();
  }

  card.onUpdate((task) => values.replaceChildren(...value(task)));
  return { element, finish };
}

const labelValues = (task) =>
  (task.labels.length ? labelBadges(task) : [h('span', { class: 'muted' }, tr('task.no_labels'))]);

const personLink = (person) => h('a', { class: 'task-person', href: `/people/${person.id}` },
  avatar(person), h('span', null, person.name), person.github_login && h('span', { class: 'badge' }, 'GitHub'));

const personValues = ({ assignees }) =>
  (assignees.length ? assignees.map(personLink) : [h('span', { class: 'muted' }, tr('task.nobody'))]);

const labelsField = (card, loadOptions) => choiceField(card, {
  name: 'labels',
  value: labelValues,
  current: ownLabels,
  createChoice: async (label) => {
    const { labels } = await loadOptions();
    const toOption = ({ id, name }) => ({ id, text: name });
    return createPicker({
      label,
      hint: card.task.labels.some(isPlatformLabel) && tr('task.labels_hint'),
      selected: ownLabels(card.task).map(toOption),
      search: searchIn(labels.filter((row) => !isPlatformLabel(row)).map(toOption)),
    });
  },
});

const assigneesField = (card) => choiceField(card, {
  name: 'assignees',
  value: personValues,
  current: (task) => task.assignees,
  createChoice: (label) => personPicker({ label, selected: card.task.assignees }),
});

const optionList = (empty, options) =>
  [h('option', { value: '' }, tr(empty)), ...options.map(({ id, name }) => h('option', { value: id }, name))];

function milestoneField(card, loadOptions) {
  const label = tr('task.milestone');
  const control = h('select');
  const saved = () => card.task.milestone?.id ?? '';
  let milestones = [];

  function draw() {
    const { value } = control;
    const { milestone } = card.task;
    const isListed = !milestone || milestones.some(({ id }) => id === milestone.id);
    const all = isListed ? milestones : [milestone, ...milestones];
    control.replaceChildren(...optionList('task.no_milestone', all.map(({ id, title }) => ({ id, name: title }))));
    control.value = value;
  }

  async function load() {
    try {
      ({ milestones } = await loadOptions());
      draw();
    } catch (error) {
      if (error.name === 'AbortError') return;
      showFailure(error);
      control.addEventListener('focus', load, { once: true });
    }
  }

  draw();
  const sync = saveItself(control, {
    name: label,
    saved,
    save: async (value) =>
      (await card.save({ milestone: milestones.find(({ id }) => id === value) ?? null })) === 'saved',
  });
  card.onUpdate(() => {
    if (![...control.options].some(({ value }) => value === saved())) draw();
    sync();
  });
  load();
  return field({ label, control });
}

const choice = ({ name, options }) => field({ label: name, control: h('select', null, optionList('task.no_value', options)) });

const PROJECT_FIELDS = {
  single_select: choice,
  iteration: choice,
  date: ({ name }) => field({ label: name, control: h('input', { type: 'date', min: FIRST_DATE }) }),
  number: ({ name }) => field({ label: name, control: h('input', { type: 'number', step: 'any', autocomplete: 'off' }) }),
  // The value goes in at once: textField marks imported Cyrillic only while it is built.
  text: ({ name }, value) => textField({ label: name, value }),
};

function projectItem(card, item) {
  const { title } = item.project;
  const isDraft = card.task.kind === 'draft';
  const valueOf = (row) => {
    const fresh = card.task.project_items.find(({ id }) => id === item.id);
    return String(fresh?.values[row.id] ?? '');
  };
  const toValue = (row, value) => (row.type === 'number' ? Number(value) : value);
  const syncs = [];

  const fields = item.fields.map((row) => {
    const element = PROJECT_FIELDS[row.type](row, valueOf(row));
    syncs.push(saveItself(element.querySelector('input, select'), {
      name: () => row.name,
      saved: () => valueOf(row),
      save: (value) => card.change(() => api.patch(`/project-items/${item.id}`, {
        field_id: row.id, value: value === '' ? null : toValue(row, value),
      })),
    }));
    return element;
  });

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
      h('div', { class: 'task-project-fields' }, fields)),
    sync: () => syncs.forEach((sync) => sync()),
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

function projectsSection(card) {
  const heading = h('h2', { tabindex: '-1' }, tr('task.projects'));
  const empty = h('p', { class: 'muted' }, tr('task.no_projects'));
  const list = h('div', { class: 'task-projects' });
  let shown = new Map();

  function draw({ project_items: items }) {
    const next = new Map(items.map((item) => [item.id, shown.get(item.id) ?? projectItem(card, item)]));
    const isSame = shown.size === next.size && [...next.keys()].every((id) => shown.has(id));
    shown = next;
    shown.forEach(({ sync }) => sync());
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

export function createTaskFields(card) {
  if (card.task.kind === 'draft') {
    return { element: h('div', { class: 'task-side' }, projectsSection(card)), destroy() {} };
  }
  const choices = [labelsField(card, card.loadOptions), assigneesField(card)];
  return {
    element: h('div', { class: 'task-side' },
      h('section', { class: 'task-section' },
        h('h2', null, tr('task.fields')),
        choices.map(({ element }) => element),
        milestoneField(card, card.loadOptions)),
      projectsSection(card)),
    // Leaving the card with an open choice is leaving its field.
    destroy: () => choices.forEach(({ finish }) => finish()),
  };
}
