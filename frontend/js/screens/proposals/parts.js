// How a proposal looks on the status page, in the queue and in the review.

import { h } from '../../lib/dom.js';
import { tr } from '../../lib/i18n.js';
import { renderMarkdown } from '../../lib/markdown.js';
import { timeElement } from '../../lib/time.js';

export const TYPES = ['task', 'idea', 'org_change'];
export const STATUSES = ['new', 'on_hold', 'declined', 'approved'];

const STATUS_CLASS = { new: 'badge badge-solid', declined: 'badge badge-faint' };

export const typeText = (type) => tr(`proposals.types.${type}`);

export const statusBadge = (status) =>
  h('span', { class: STATUS_CLASS[status] ?? 'badge' }, tr(`proposals.statuses.${status}`));

export const fact = (label, value) => h('div', null, h('dt', null, tr(label)), h('dd', null, value));

// Strangers write proposals: see renderMarkdown about their pictures.
const strangerText = (source) => renderMarkdown(source, { showImages: false });

export const bodyPanel = ({ body }) => h('section', { class: 'panel' }, strangerText(body));

const historyStep = ({ to_status: status, admin_name: admin, comment, created_at: time }) =>
  h('li', null,
    h('p', { class: 'proposal-marks' }, statusBadge(status), admin && h('span', null, admin), timeElement(time)),
    comment && strangerText(comment));

export const historyPanel = (proposal) => h('section', { class: 'panel' },
  h('h2', null, tr('proposals.history')),
  h('ol', { class: 'proposal-history' },
    [{ to_status: 'new', created_at: proposal.created_at }, ...proposal.reviews].map(historyStep)));
