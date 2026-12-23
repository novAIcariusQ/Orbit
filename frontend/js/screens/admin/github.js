// The connection with GitHub: organisations, what belongs to the backlog, synchronisation.

import { api, errorText } from '../../lib/api.js';
import { h } from '../../lib/dom.js';
import { t, tr } from '../../lib/i18n.js';
import { timeElement } from '../../lib/time.js';
import { announce } from '../../ui/announcer.js';
import { checkbox } from '../../ui/form.js';
import { pager } from '../../ui/pager.js';
import { emptyState } from '../../ui/states.js';
import { toast } from '../../ui/toast.js';
import { dataRow, dataTable, intro, pagedRegion, requestButton } from './parts.js';

const POLL_INTERVAL = 2000;
const WEBHOOK_BADGES = { ok: 'badge badge-solid', failing: 'badge', never: 'badge badge-faint' };
const ERROR_COLUMNS = [tr('admin.github.error_time'), tr('admin.github.error_source'), tr('admin.github.error_message')];

const wait = (time) => new Promise((resolve) => { setTimeout(resolve, time); });

// Saved at once; a refused change puts the switch back.
function sourceSwitch(kind, source) {
  const label = checkbox({
    id: `source-${source.id}`, role: 'switch', label: source.name, checked: !source.is_excluded, onchange: save,
  });
  const input = label.querySelector('input');

  async function save() {
    const isIncluded = input.checked;
    input.disabled = true;
    try {
      await api.patch(`/admin/github/${kind}/${source.id}`, { is_excluded: !isIncluded });
      toast(t(isIncluded ? 'admin.github.included' : 'admin.github.excluded', { name: source.name }));
    } catch (error) {
      input.checked = !isIncluded;
      toast(errorText(error), { isError: true });
    }
    input.disabled = false;
    if (document.activeElement === document.body) input.focus({ preventScroll: true });
  }
  return label;
}

const sourceGroup = (kind, sources) => sources.length > 0
  && h('fieldset', { class: 'source-group' },
    h('legend', null, tr(`admin.github.${kind}`)),
    h('div', { class: 'source-list' }, sources.map((source) => sourceSwitch(kind, source))));

const fact = (label, value) => h('div', null, h('dt', null, label), h('dd', null, value));
const moment = (iso) => (iso ? timeElement(iso) : tr('admin.github.not_yet'));

const organizationPanel = (organization) => h('section', { class: 'panel' },
  h('h2', null, organization.login),
  h('dl', { class: 'facts' },
    fact(tr('admin.github.webhook'), h('span', { class: WEBHOOK_BADGES[organization.webhook_status] },
      tr(`admin.github.webhook_status.${organization.webhook_status}`))),
    fact(tr('admin.github.webhook_last'), moment(organization.webhook_last_at)),
    fact(tr('admin.github.last_sync'), moment(organization.last_synced_at))),
  h('p', null, tr(`admin.github.webhook_meaning.${organization.webhook_status}`)),
  sourceGroup('repositories', organization.repositories),
  sourceGroup('projects', organization.projects));

const errorRow = (problem) => dataRow(ERROR_COLUMNS, [timeElement(problem.created_at), problem.source, problem.message]);

async function loadErrors(query, signal) {
  const page = await api.get('/admin/github/errors', { query: { page: query.get('page') }, signal });
  if (!page.total) return [h('p', { class: 'muted' }, tr('admin.github.no_errors'))];
  return [
    dataTable(tr('admin.github.errors'), ERROR_COLUMNS, page.items.map(errorRow)),
    pager(page, (number) => `/admin/github?page=${number}`) ?? '',
  ];
}

export async function tab({ query, signal }) {
  const errors = pagedRegion({ signal, label: tr('admin.github.errors'), load: loadErrors });
  const [settings] = await Promise.all([api.get('/admin/github', { signal }), errors.show(query)]);

  const organizations = h('div');
  function drawOrganizations(rows) {
    const focused = document.activeElement.id;
    organizations.replaceChildren(...(rows.length
      ? rows.map(organizationPanel)
      : [emptyState(tr('admin.github.empty_title'), tr('admin.github.empty_text'))]));
    if (focused) document.getElementById(focused)?.focus({ preventScroll: true });
  }

  const progress = h('p', { class: 'sync-progress', hidden: true }, tr('admin.github.syncing'));

  // Ends with an AbortError once the user has left: the signal stops the next request.
  async function followSync() {
    progress.hidden = false;
    announce(t('admin.github.syncing'));
    let current;
    try {
      do {
        await wait(POLL_INTERVAL);
        current = await api.get('/admin/github', { signal });
      } while (current.sync_running);
    } finally {
      progress.hidden = true;
    }
    drawOrganizations(current.organizations);
    toast(t('admin.github.synced'));
    await errors.show();
  }

  let isRunning = settings.sync_running;
  const sync = requestButton({
    text: tr('admin.github.sync'),
    className: 'button button-primary',
    run: async () => {
      if (!isRunning) await api.post('/admin/github/sync');
      isRunning = false;
      await followSync();
    },
  });
  // Follow a synchronisation that was started before this page was opened.
  if (isRunning) sync.click();

  drawOrganizations(settings.organizations);
  return {
    content: [
      intro(tr('admin.github.intro'),
        settings.install_url && h('a', { class: 'button', href: settings.install_url }, tr('admin.github.add')), sync),
      progress,
      organizations,
      h('section', { class: 'admin-section' }, h('h2', null, tr('admin.github.errors')), errors.element),
    ],
    update: errors.update,
  };
}
