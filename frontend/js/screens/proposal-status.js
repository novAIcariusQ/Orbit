// What the author sees at the address given after sending. No names of reviewers.

import { api } from '../lib/api.js';
import { h } from '../lib/dom.js';
import { timeElement } from '../lib/time.js';
import { invalidLink } from './guest-task.js';
import { bodyPanel, fact, historyPanel, statusBadge, typeText } from './proposals/parts.js';

export async function screen({ params, signal }) {
  let proposal;
  try {
    proposal = await api.get(`/proposals/status/${encodeURIComponent(params.token)}`, { signal });
  } catch (error) {
    if (error.code === 'link_invalid') return invalidLink();
    throw error;
  }
  return {
    title: () => proposal.title,
    content: h('div', { class: 'narrow proposal-page' },
      h('dl', { class: 'facts' },
        fact('proposals.status', statusBadge(proposal.status)),
        fact('proposals.type', typeText(proposal.type)),
        fact('proposals.sent', timeElement(proposal.created_at))),
      bodyPanel(proposal),
      historyPanel(proposal)),
  };
}
