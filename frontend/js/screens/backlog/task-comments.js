// Comments and history of a task. Neither delays the card: comments load right after
// it, the history when it is opened. `card` is described in task-view.js.

import { api, errorText } from '../../lib/api.js';
import { h } from '../../lib/dom.js';
import { formatDate } from '../../lib/format.js';
import { hasText, t, tr } from '../../lib/i18n.js';
import { renderMarkdown } from '../../lib/markdown.js';
import { timeElement } from '../../lib/time.js';
import { buildForm } from '../../ui/form.js';
import { avatar } from '../../ui/people.js';
import { toast } from '../../ui/toast.js';
import { markdownField } from '../../ui/markdown-field.js';

const note = (key) => h('p', { class: 'muted' }, tr(key));

// Puts the answer into `target`. A failure stays there too, with a way to try again.
export async function fill(target, request, draw) {
  try {
    target.replaceChildren(draw(await request()));
  } catch (error) {
    if (error.name === 'AbortError') return;
    target.replaceChildren(
      h('p', { class: 'field-problem' }, () => errorText(error)),
      h('button', { type: 'button', class: 'button button-small', onclick: () => fill(target, request, draw) }, tr('common.retry')));
  }
}

const commentItem = (comment) => h('li', { class: 'comment' },
  h('p', { class: 'comment-head' },
    avatar({ name: comment.author, avatar_url: comment.avatar_url }),
    h('strong', null, comment.author), timeElement(comment.created_at)),
  renderMarkdown(comment.body));

function commentForm(card, onAdded) {
  const input = markdownField({
    name: 'body', label: tr('task.comments.new'), hint: tr('task.body_hint'), required: true, rows: 4,
  });
  const control = input.querySelector('textarea');
  const reportUnsaved = () => card.setUnsaved('comment', control.value.trim() !== '');

  const form = buildForm({
    fields: [input],
    submit: tr('task.comments.add'),
    onSubmit: async ({ body }) => {
      const comment = await card.change(() => api.post(`/tasks/${card.task.id}/comments`, { body }));
      // More may have been typed while the request ran.
      if (control.value.trim() === body) control.value = '';
      reportUnsaved();
      onAdded(comment);
      toast(t('task.comments.added'));
    },
  });
  form.addEventListener('input', reportUnsaved);
  return form;
}

export function createComments(card) {
  const list = h('div', { class: 'task-comments' }, note('common.loading'));
  let comments = null;

  const draw = () => (comments.length
    ? h('ul', { class: 'comments' }, comments.map(commentItem))
    : note('task.comments.empty'));

  const load = () => fill(list, () => api.get(`/tasks/${card.task.id}/comments`, { signal: card.signal }), (answer) => {
    comments = answer;
    return draw();
  });

  function show(comment) {
    if (!comments) {
      load();
      return;
    }
    comments.push(comment);
    list.replaceChildren(draw());
  }

  load();
  return h('section', { class: 'task-section' },
    h('h2', null, tr('task.comments.title')), list, commentForm(card, show));
}

const CALENDAR_DAY = /^\d{4}-\d{2}-\d{2}$/;

// A project field has its own name; the rest are fields of the task.
const fieldName = (name) => (hasText(`task.history.fields.${name}`) ? t(`task.history.fields.${name}`) : name);

function eventText({ field, before, after }) {
  if (field === 'body') return t('task.history.body');
  const shown = (value) => {
    if (!value) return t('task.none');
    if (field === 'state') return t(`backlog.state.${value}`);
    return CALENDAR_DAY.test(value) ? formatDate(value) : value;
  };
  return t('task.history.change', { field: fieldName(field), before: shown(before), after: shown(after) });
}

const eventItem = (event) => h('li', { class: 'comment' },
  h('p', { class: 'comment-head' },
    h('strong', null, event.actor ?? tr('task.history.platform')), timeElement(event.created_at)),
  h('p', null, () => eventText(event)));

export function createHistory(card) {
  const list = h('div', null, note('common.loading'));
  const load = () => fill(list, () => api.get(`/tasks/${card.task.id}/history`, { signal: card.signal }), (events) =>
    (events.length ? h('ul', { class: 'comments' }, events.map(eventItem)) : note('task.history.empty')));
  const loadWhenOpen = () => { if (element.open) load(); };

  const element = h('details', { class: 'task-section task-history', ontoggle: loadWhenOpen },
    h('summary', null, h('h2', null, tr('task.history.title'))), list);
  card.onUpdate(loadWhenOpen);
  return element;
}
