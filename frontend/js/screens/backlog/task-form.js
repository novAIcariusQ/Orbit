// The form for a new task, on its own page and in the review of a proposal.
//
//   createTaskForm({ filters, initial: { title, body }, submit: tr('...'), onSubmit: async (task) => {} })
//
// `filters` is the answer of /api/backlog/filters, `task` matches TaskCreate. The form
// fires `input` for every change, choices in the pickers included.

import { api, errorText } from '../../lib/api.js';
import { h } from '../../lib/dom.js';
import { tr } from '../../lib/i18n.js';
import { buildForm, selectField, textField } from '../../ui/form.js';
import { markdownField } from '../../ui/markdown-field.js';
import { personPicker } from '../../ui/people.js';
import { createPicker, searchIn } from '../../ui/picker.js';

const TITLE_MAX = 256;

// Labels and milestones belong to a repository, so they change together with it.
function repositoryOptions(onChange) {
  const element = h('div', { class: 'task-form-pair' },
    h('p', { class: 'field-hint' }, tr('backlog.form.options_hint')));
  let labels = null;
  let milestone = null;
  let loads = 0;
  let loading = null;
  let failure = null;

  // The same name in another repository is another label: carry the choice over by name.
  const pickerFor = (label, options, previous, isSingle) => {
    const names = previous?.items.map((item) => item.text) ?? [];
    return createPicker({
      label, isSingle, onChange, search: searchIn(options),
      selected: options.filter((option) => names.includes(option.text)),
    });
  };

  function draw(answer) {
    labels = pickerFor(tr('backlog.form.labels'),
      answer.labels.map(({ id, name }) => ({ id, text: name })), labels, false);
    milestone = pickerFor(tr('backlog.form.milestone'),
      answer.milestones.map(({ id, title }) => ({ id, text: title })), milestone, true);
    element.replaceChildren(labels.element, milestone.element);
  }

  function showFailure(error, repositoryId) {
    failure = error;
    element.replaceChildren(
      h('p', { class: 'field-problem' }, () => errorText(error)),
      h('button', { type: 'button', class: 'button', onclick: () => choose(repositoryId) }, tr('common.retry')));
  }

  async function load(repositoryId) {
    const mine = (loads += 1);
    const answer = await api.get(`/repositories/${repositoryId}/options`).catch((error) => error);
    if (mine !== loads) return;
    if (answer instanceof Error) showFailure(answer, repositoryId);
    else draw(answer);
  }

  function choose(repositoryId) {
    failure = null;
    loading = load(repositoryId);
  }

  return {
    element,
    choose,
    async read() {
      await loading;
      // Without its options the task would be created without the labels on the screen.
      if (failure) throw failure;
      return { label_ids: labels?.ids ?? [], milestone_id: milestone?.ids[0] ?? null };
    },
  };
}

export function createTaskForm({ filters, initial = {}, submit, onSubmit }) {
  const loginOf = ({ organization_id: id }) => filters.organizations.find((row) => row.id === id)?.login;
  const nameFirst = (text) => ({ value: '', text: tr(text) });
  const reportChange = () => form.dispatchEvent(new Event('input'));
  const options = repositoryOptions(reportChange);
  const assignees = personPicker({ label: tr('backlog.form.assignees'), onChange: reportChange });

  const form = buildForm({
    class: 'form task-form',
    fields: [
      selectField({
        name: 'repository_id',
        label: tr('backlog.form.repository'),
        required: true,
        options: [
          nameFirst('backlog.form.choose_repository'),
          ...filters.repositories.map((row) => ({ value: row.id, text: `${loginOf(row)}/${row.name}` })),
        ],
        onchange: ({ target }) => { if (target.value) options.choose(target.value); },
      }),
      textField({
        name: 'title', label: tr('backlog.form.title'), required: true, maxlength: TITLE_MAX, value: initial.title,
      }),
      markdownField({
        name: 'body',
        label: tr('backlog.form.body'),
        hint: tr('backlog.form.body_hint'),
        rows: 10,
        value: initial.body,
        // A ready text comes from a guest: a picture could tell their server who reads it.
        showImages: !initial.body,
      }),
      options.element,
      h('div', { class: 'task-form-pair' },
        assignees.element,
        selectField({
          name: 'project_id',
          label: tr('backlog.form.project'),
          options: [
            nameFirst('backlog.form.no_project'),
            ...filters.projects.map((row) => ({ value: row.id, text: `${loginOf(row)} / ${row.title}` })),
          ],
        })),
    ],
    submit,
    onSubmit: async (values) => onSubmit({
      ...values, body: values.body ?? '', ...await options.read(), assignee_ids: assignees.ids,
    }),
  });
  return form;
}
