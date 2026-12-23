// Every active guest link of the platform.

import { api } from '../../lib/api.js';
import { h } from '../../lib/dom.js';
import { formatDateTime, formatNumber } from '../../lib/format.js';
import { t, tr } from '../../lib/i18n.js';
import { confirmDialog } from '../../ui/dialog.js';
import { emptyState } from '../../ui/states.js';
import { toast } from '../../ui/toast.js';
import { dataRow, dataTable, intro, requestButton } from './parts.js';

const COLUMNS = [
  tr('admin.links.task'), tr('admin.links.author'), tr('admin.links.expires'),
  tr('admin.links.comments'), tr('admin.links.views'), tr('admin.actions'),
];

const linkRow = (link, revoke) => dataRow(COLUMNS, [
  h('a', { href: `/backlog/tasks/${link.task_id}` }, link.task_title),
  link.created_by_name,
  link.expires_at
    ? h('time', { datetime: link.expires_at }, () => formatDateTime(link.expires_at))
    : tr('admin.links.no_expiry'),
  tr(link.show_comments ? 'admin.links.comments_shown' : 'admin.links.comments_hidden'),
  () => formatNumber(link.views),
  h('div', { class: 'row-actions' }, requestButton({
    text: tr('admin.links.revoke'), label: tr('admin.links.revoke_name', { task: link.task_title }), run: () => revoke(link),
  })),
]);

export async function tab({ signal }) {
  let links = await api.get('/share-links', { signal });
  const list = h('div');

  const draw = () => list.replaceChildren(links.length
    ? dataTable(tr('admin.tabs.links'), COLUMNS, links.map((link) => linkRow(link, revoke)))
    : emptyState(tr('admin.links.empty_title'), tr('admin.links.empty_text')));

  async function revoke(link) {
    const isSure = await confirmDialog({
      title: tr('admin.links.revoke_title'),
      text: tr('admin.links.revoke_text', { task: link.task_title }),
      action: tr('admin.links.revoke'),
    });
    if (!isSure) return;
    await api.delete(`/share-links/${link.id}`);
    links = links.filter((other) => other !== link);
    draw();
    toast(t('admin.links.revoked'));
  }

  draw();
  return { content: [intro(tr('admin.links.intro')), list] };
}
