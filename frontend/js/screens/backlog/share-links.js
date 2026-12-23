// Guest links of one task: a dialog that creates, lists and revokes them.

import { api, errorText } from '../../lib/api.js';
import { h } from '../../lib/dom.js';
import { formatDateTime } from '../../lib/format.js';
import { t, tr } from '../../lib/i18n.js';
import { currentUser, isAdmin } from '../../lib/session.js';
import { timeElement } from '../../lib/time.js';
import { announce } from '../../ui/announcer.js';
import { confirmDialog, openDialog } from '../../ui/dialog.js';
import { buildForm, checkbox, field, selectField } from '../../ui/form.js';
import { toast } from '../../ui/toast.js';
import { fill } from './task-comments.js';

const DAY = 24 * 60 * 60 * 1000;
const DAYS = [1, 7, 30];

const today = () => {
  const now = new Date();
  return new Date(now - now.getTimezoneOffset() * 60 * 1000).toISOString().slice(0, 10);
};

function expiryDate({ expiry, until }) {
  if (expiry === 'never') return null;
  // Without a time zone the browser reads this as local time.
  if (expiry === 'date') return new Date(`${until}T23:59:59`).toISOString();
  return new Date(Date.now() + Number(expiry) * DAY).toISOString();
}

function linkForm(task, onCreated) {
  const until = h('input', {
    type: 'date', name: 'until', required: true, min: today(), disabled: true,
    oninput: () => until.setCustomValidity(until.value && until.value < today() ? t('task.share.past') : ''),
  });
  const untilField = field({ label: tr('task.share.until'), hint: tr('task.share.until_hint'), control: until });
  untilField.hidden = true;

  return buildForm({
    fields: [
      selectField({
        name: 'expiry',
        label: tr('task.share.expiry'),
        required: true,
        options: [
          { value: 'never', text: tr('task.share.never') },
          ...DAYS.map((count) => ({ value: count, text: tr('task.share.days', { count }) })),
          { value: 'date', text: tr('task.share.date') },
        ],
        onchange: ({ target }) => {
          until.disabled = target.value !== 'date';
          untilField.hidden = until.disabled;
        },
      }),
      untilField,
      checkbox({ name: 'show_comments', label: tr('task.share.show_comments') }),
    ],
    submit: tr('task.share.create'),
    onSubmit: async (values) => {
      onCreated(await api.post(`/tasks/${task.id}/share-links`, {
        expires_at: expiryDate(values), show_comments: values.show_comments,
      }));
      // A toast would cover the address on a phone.
      announce(t('task.share.created'));
    },
  });
}

function newAddress({ token }) {
  const address = h('input', { type: 'text', readonly: true, value: `${location.origin}/t/${token}`, onfocus: () => address.select() });
  const copy = h('button', { type: 'button', class: 'button button-primary', onclick: write }, tr('task.share.copy'));

  async function write() {
    try {
      await navigator.clipboard.writeText(address.value);
      toast(t('task.share.copied'));
    } catch {
      // Without HTTPS there is no clipboard, and a browser may refuse it anyway.
      address.focus();
      toast(t('task.share.copy_failed'), { isError: true });
    }
  }

  return {
    element: field({
      label: tr('task.share.address'),
      hint: tr('task.share.once'),
      control: address,
      body: h('div', { class: 'share-address' }, address, copy),
    }),
    focus: () => copy.focus(),
  };
}

const linkFacts = (link) => [
  () => (link.expires_at
    ? t('task.share.works_until', { date: formatDateTime(link.expires_at) })
    : t('task.share.no_expiry')),
  ' \u00b7 ', tr(link.show_comments ? 'task.share.with_comments' : 'task.share.without_comments'),
  ' \u00b7 ', tr('task.share.views', { count: link.views }),
];

const linkItem = (link, revoke) => h('li', { class: 'share-link' },
  h('div', null,
    h('p', null, tr('task.share.by', { name: link.created_by_name }), ' \u00b7 ', timeElement(link.created_at)),
    h('p', { class: 'muted' }, linkFacts(link))),
  (isAdmin() || link.created_by === currentUser().id) && h('button', {
    type: 'button',
    class: 'button button-small',
    'aria-label': () => t('task.share.revoke_named', { name: link.created_by_name, date: formatDateTime(link.created_at) }),
    onclick: () => revoke(link),
  }, tr('task.share.revoke')));

function activeLinks(task) {
  const heading = h('h3', { tabindex: '-1' }, tr('task.share.active'));
  const list = h('div', null, h('p', { class: 'muted' }, tr('common.loading')));

  const load = () => fill(list, () => api.get(`/tasks/${task.id}/share-links`), (links) => (links.length
    ? h('ul', { class: 'share-links' }, links.map((link) => linkItem(link, revoke)))
    : h('p', { class: 'muted' }, tr('task.share.empty'))));

  async function revoke(link) {
    const isSure = await confirmDialog({
      title: tr('task.share.revoke_title'), text: tr('task.share.revoke_text'), action: tr('task.share.revoke_action'),
    });
    if (!isSure) return;
    try {
      await api.delete(`/share-links/${link.id}`);
      toast(t('task.share.revoked'));
    } catch (error) {
      toast(errorText(error), { isError: true });
    }
    await load();
    heading.focus();
  }

  load();
  return { element: h('section', { class: 'share-active' }, heading, list), load };
}

export function openShareDialog(task) {
  const links = activeLinks(task);
  const created = h('div', { hidden: true });

  function showAddress(link) {
    const address = newAddress(link);
    created.replaceChildren(address.element);
    created.hidden = false;
    address.focus();
    links.load();
  }

  return openDialog({
    title: tr('task.share.title'),
    content: () => [h('p', null, tr('task.share.intro')), linkForm(task, showAddress), created, links.element],
  });
}
