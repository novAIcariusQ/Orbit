// One proposal for its reviewer: the text, the author, the history and the decision.

import { api } from '../lib/api.js';
import { h } from '../lib/dom.js';
import { tr } from '../lib/i18n.js';
import { timeElement } from '../lib/time.js';
import { decisionPanel } from './proposals/decision.js';
import { bodyPanel, fact, historyPanel, statusBadge, typeText } from './proposals/parts.js';

const facts = (proposal) => h('dl', { class: 'facts' },
  fact('proposals.status', statusBadge(proposal.status)),
  fact('proposals.type', typeText(proposal.type)),
  fact('proposals.author', proposal.author_name ?? tr('proposals.no_name')),
  proposal.author_email
    && fact('proposals.email', h('a', { href: `mailto:${proposal.author_email}` }, proposal.author_email)),
  fact('proposals.sent', timeElement(proposal.created_at)),
  proposal.created_task_id
    && fact('proposals.created_task', h('a', { href: `/backlog/tasks/${proposal.created_task_id}` }, tr('proposals.open_task'))));

export async function screen({ params, signal }) {
  const proposal = await api.get(`/proposals/${encodeURIComponent(params.id)}`, { signal });
  return {
    title: () => proposal.title,
    actions: h('a', { class: 'button', href: '/proposals' }, tr('proposals.all')),
    content: h('div', { class: 'proposal-review' },
      h('div', { class: 'proposal-page' }, facts(proposal), bodyPanel(proposal)),
      decisionPanel(proposal),
      historyPanel(proposal)),
  };
}
