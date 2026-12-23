// Who may sign in: the list of GitHub logins and e-mail addresses.

import { api, ApiError } from '../../lib/api.js';
import { h } from '../../lib/dom.js';
import { t, tr } from '../../lib/i18n.js';
import { currentUser } from '../../lib/session.js';
import { timeElement } from '../../lib/time.js';
import { confirmDialog, openDialog } from '../../ui/dialog.js';
import { buildForm, textField } from '../../ui/form.js';
import { toast } from '../../ui/toast.js';
import { accountName, dataRow, dataTable, intro, requestButton } from './parts.js';

const COLUMNS = [
  tr('admin.access.account'), tr('admin.access.role'), tr('admin.access.status'),
  tr('admin.access.last_login'), tr('admin.actions'),
];

const askAccount = () => openDialog({
  title: tr('admin.access.add'),
  content: (close) => buildForm({
    fields: [
      h('p', null, tr('admin.access.add_text')),
      textField({
        name: 'github_login', label: tr('admin.access.github_login'), hint: tr('admin.access.github_login_hint'),
        pattern: '[A-Za-z0-9][A-Za-z0-9\\-]*', maxlength: 39, autocapitalize: 'none', spellcheck: 'false', autofocus: true,
      }),
      textField({ name: 'email', type: 'email', label: tr('auth.email'), maxlength: 254 }),
    ],
    submit: tr('admin.access.add'),
    onSubmit: async (values) => {
      if (!values.github_login && !values.email) {
        throw new ApiError(422, { code: 'account_empty', field: 'github_login' });
      }
      close(await api.post('/admin/accounts', values));
    },
  }),
});

const identity = (account, isOwn) => [
  h('strong', null, accountName(account)), ' ',
  account.github_login && h('span', { class: 'badge badge-faint' }, 'GitHub'), ' ',
  isOwn && h('span', { class: 'badge' }, tr('admin.access.own')),
  account.github_login && account.email && h('div', null, account.email),
];

function accountRow(account) {
  const name = accountName(account);
  const isOwn = account.id === currentUser().id;

  async function setActive(isActive) {
    const isSure = isActive || await confirmDialog({
      title: tr('admin.access.disable_title', { name }),
      text: tr('admin.access.disable_text'),
      action: tr('admin.access.disable'),
    });
    if (!isSure) return;
    const next = accountRow(await api.patch(`/admin/accounts/${account.id}`, { is_active: isActive }));
    row.replaceWith(next);
    next.querySelector('button').focus();
    toast(t(isActive ? 'admin.access.enabled' : 'admin.access.disabled', { name }));
  }

  async function remove() {
    const isSure = await confirmDialog({
      title: tr('admin.access.delete_title', { name }),
      text: tr('admin.access.delete_text'),
      action: tr('admin.access.delete'),
    });
    if (!isSure) return;
    await api.delete(`/admin/accounts/${account.id}`);
    row.remove();
    toast(t('admin.access.deleted', { name }));
  }

  const actions = () => h('div', { class: 'row-actions' },
    account.is_active
      ? requestButton({
        text: tr('admin.access.disable'), label: tr('admin.access.disable_name', { name }), run: () => setActive(false),
      })
      : requestButton({
        text: tr('admin.access.enable'), label: tr('admin.access.enable_name', { name }), run: () => setActive(true),
      }),
    requestButton({ text: tr('common.delete'), label: tr('admin.delete_name', { name }), run: remove }));

  const row = dataRow(COLUMNS, [
    identity(account, isOwn),
    tr(`admin.access.roles.${account.role}`),
    account.is_active
      ? h('span', { class: 'badge badge-solid' }, tr('admin.access.active'))
      : h('span', { class: 'badge badge-faint' }, tr('admin.access.inactive')),
    account.last_login_at ? timeElement(account.last_login_at) : tr('admin.access.never'),
    !isOwn && actions(),
  ]);
  return row;
}

export async function tab({ signal }) {
  const accounts = await api.get('/admin/accounts', { signal });
  const table = dataTable(tr('admin.tabs.access'), COLUMNS, accounts.map(accountRow));

  async function add() {
    const account = await askAccount();
    if (!account) return;
    table.tBodies[0].prepend(accountRow(account));
    toast(t('admin.access.added', { name: accountName(account) }));
  }

  return {
    content: [
      intro(tr('admin.access.intro'),
        h('button', { type: 'button', class: 'button button-primary', onclick: add }, tr('admin.access.add'))),
      table,
    ],
  };
}
