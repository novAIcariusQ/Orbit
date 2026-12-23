// The fields of a task that save themselves: labels, assignees, milestone, projects.
//
//   const fields = createTaskFields(card);    // `card` is described in task-view.js
//   fields.element, fields.destroy()

import { h } from '../../lib/dom.js';
import { t, tr } from '../../lib/i18n.js';
import { field } from '../../ui/form.js';
import { avatar, personPicker } from '../../ui/people.js';
import { createPicker, searchIn } from '../../ui/picker.js';
import { toast } from '../../ui/toast.js';
import { isPlatformLabel, ownLabels } from './conflict.js';
import { fillSelect, hasOption, saveItself, showFailure } from './saving-control.js';
import { labelBadges } from './task-list.js';
import { projectsSection } from './task-projects.js';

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
        editing.isSaving = false;
        picker.element.inert = false;
        return;
      } finally {
        element.removeAttribute('aria-busy');
      }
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

function milestoneField(card, loadOptions) {
  const label = tr('task.milestone');
  const control = h('select');
  const saved = () => card.task.milestone?.id ?? '';
  let milestones = [];
  let offered = [];

  function draw() {
    const { milestone } = card.task;
    const isListed = !milestone || milestones.some(({ id }) => id === milestone.id);
    // The API lists open milestones only, and the task may have a closed one.
    offered = isListed ? milestones : [milestone, ...milestones];
    fillSelect(control, 'task.no_milestone', offered.map(({ id, title }) => ({ id, name: title })));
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
  const sync = saveItself(card, control, {
    name: label,
    saved,
    save: (value, seen) => card.save({ milestone: offered.find(({ id }) => id === value) ?? null }, seen),
  });
  card.onUpdate(() => {
    if (!hasOption(control, saved())) draw();
    sync();
  });
  load();
  return field({ label, control });
}

export function createTaskFields(card) {
  if (card.task.kind === 'draft') {
    const { assignees } = card.task;
    return {
      element: h('div', { class: 'task-side' },
        assignees.length > 0 && h('section', { class: 'task-section' },
          h('h2', null, tr('task.fields')),
          h('p', { class: 'label' }, tr('task.assignees')),
          h('div', { class: 'task-values' }, personValues(card.task))),
        projectsSection(card)),
      destroy() {},
    };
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
