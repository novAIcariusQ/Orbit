// One task by a guest link. Nothing here leads to other tasks.

import { api } from '../lib/api.js';
import { h } from '../lib/dom.js';
import { tr } from '../lib/i18n.js';
import { renderMarkdown } from '../lib/markdown.js';
import { timeElement } from '../lib/time.js';
import { emptyState } from '../ui/states.js';

export const invalidLink = () => ({
  title: tr('guest.link_invalid_title'),
  content: h('div', { class: 'narrow' }, emptyState(tr('guest.link_invalid_title'), tr('guest.link_invalid_text'))),
});

const fact = (label, value) => h('div', null, h('dt', null, label), h('dd', null, value));

const commentItem = (comment) => h('li', { class: 'comment' },
  h('p', { class: 'comment-head' }, h('strong', null, comment.author), ' ', timeElement(comment.created_at)),
  renderMarkdown(comment.body));

export async function screen({ params, signal }) {
  let task;
  try {
    task = await api.get(`/guest/tasks/${encodeURIComponent(params.token)}`, { signal });
  } catch (error) {
    if (error.code === 'link_invalid') return invalidLink();
    throw error;
  }
  return {
    title: () => task.title,
    content: h('div', { class: 'narrow guest-task' },
      h('p', { class: 'task-marks' },
        h('span', { class: task.state === 'closed' ? 'badge badge-solid' : 'badge' }, tr(`guest.state.${task.state}`)),
        ' ', task.labels.map((label) => [h('span', { class: 'badge badge-faint' }, label.name), ' '])),
      h('dl', { class: 'facts' },
        task.status && fact(tr('guest.status'), task.status),
        fact(tr('guest.assignees'), task.assignees.length ? task.assignees.join(', ') : tr('guest.nobody')),
        fact(tr('guest.updated'), timeElement(task.updated_at))),
      h('section', { class: 'panel' }, task.body ? renderMarkdown(task.body) : h('p', { class: 'muted' }, tr('guest.no_description'))),
      task.comments && h('section', { class: 'panel' },
        h('h2', null, tr('guest.comments')),
        task.comments.length
          ? h('ul', { class: 'comments' }, task.comments.map(commentItem))
          : h('p', { class: 'muted' }, tr('guest.no_comments')))),
  };
}
