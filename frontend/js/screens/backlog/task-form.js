// The form for a new task, on its own page and in the review of a proposal.
//
//   createTaskForm({ filters, initial: { title, body }, submit: tr('...'), onSubmit: async (task) => {} })
//
// `filters` is the answer of /api/backlog/filters, `task` matches TaskCreate. The form
// fires `input` for every change, choices in the pickers included.

import { api, errorText } from '../../lib/api.js';
import { h } from '../../lib/dom.js';
import { tr } from '../../lib/i18n.js';
import { renderMarkdown } from '../../lib/markdown.js';
import { buildForm, selectField, textArea, textField } from '../../ui/form.js';
import { personPicker } from '../../ui/people.js';
import { createPicker, searchIn } from '../../ui/picker.js';

const TITLE_MAX = 256;

// A text area with a switch between the text and what it will look like.
export function markdownField({ showImages = true, ...props }) {
  const element = textArea(props);
  const control = element.querySelector('textarea');
  const editor = element.lastElementChild;
  const preview = h('div', { class: 'markdown-preview', hidden: true });

  const show = (isPreview) => {
    editor.hidden = isPreview;
    preview.hidden = !isPreview;
    writeButton.setAttribute('aria-pressed', String(!isPreview));
    previewButton.setAttribute('aria-pressed', String(isPreview));
  };
  const showText = () => show(false);
  const showPreview = () => {
    preview.replaceChildren(control.value.trim()
      ? renderMarkdown(control.value, { showImages })
      : h('p', { class: 'muted' }, tr('backlog.form.preview_empty')));
    show(true);
    // The form moves the focus to a wrong field, and a hidden one cannot take it.
    control.form.addEventListener('submit', showText, { capture: true, once: true });
  };
  const modeButton = (key, isPressed, onclick) => h('button', {
    type: 'button', class: 'button button-small', 'aria-pressed': String(isPressed), onclick,
  }, tr(key));
  const writeButton = modeButton('backlog.form.write', true, showText);
  const previewButton = modeButton('backlog.form.preview', false, showPreview);

  editor.before(h('div', { class: 'switch', role: 'group', 'aria-label': tr('backlog.form.body_view') },
    writeButton, previewButton));
  editor.after(preview);
  return element;
}

// Labels and milestones belong to a repository, so they change together with it.
function repositoryOptions(onChange) {
  const element = h('div', { class: 'task-form-pair' },
    h('p', { class: 'field-hint' }, tr('backlog.form.options_hint')));
  let labels = null;
  let milestone = null;
  let loads = 0;
  let loading = null;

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
    labels = null;
    milestone = null;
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
    loading = load(repositoryId);
  }

  return {
    element,
    choose,
    async read() {
      await loading;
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
