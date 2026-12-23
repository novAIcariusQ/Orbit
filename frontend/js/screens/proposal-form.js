// The public form. Guests see it first, so it has to stand up to spam as well.

import { api } from '../lib/api.js';
import { h } from '../lib/dom.js';
import { t, tr } from '../lib/i18n.js';
import { reload } from '../lib/router.js';
import { buildForm, field, textField } from '../ui/form.js';
import { toast } from '../ui/toast.js';
import { longText } from './proposals/long-text.js';
import { typeText, TYPES } from './proposals/parts.js';
import { protectText } from './proposals/protect-text.js';

const TITLE_MAX = 120;
const BODY_MAX = 5000;
const NAME_MAX = 60;

const openForm = async (signal) => (await api.get('/proposals/form', { signal })).form_token;

const typeCard = (type) => h('label', { class: 'type-card' },
  h('input', { type: 'radio', name: 'type', value: type, checked: type === TYPES[0] }),
  h('span', null,
    h('strong', null, typeText(type)),
    h('span', { class: 'field-hint' }, tr(`proposals.type_hints.${type}`))));

const typeCards = () => h('fieldset', { class: 'type-cards' },
  h('legend', null, tr('proposals.type')), TYPES.map(typeCard));

// Bots fill in every field. People, screen readers, Tab and autofill pass this one by.
const trap = () => h('div', { class: 'proposal-trap', 'aria-hidden': 'true' },
  h('label', null, tr('proposals.trap'),
    h('input', { type: 'text', name: 'website', tabindex: '-1', autocomplete: 'off' })));

async function copy(input) {
  try {
    await navigator.clipboard.writeText(input.value);
    toast(t('proposals.copied'));
  } catch {
    input.focus();
    toast(t('proposals.copy_failed'), { isError: true });
  }
}

function sentPanel(token, email) {
  const path = `/p/${token}`;
  const address = h('input', {
    type: 'text', readonly: true, value: location.origin + path, onfocus: ({ target }) => target.select(),
  });
  const copyButton = h('button', { type: 'button', class: 'button button-primary', onclick: () => copy(address) }, tr('proposals.copy'));
  return h('section', { class: 'panel' },
    h('h2', { class: 'proposal-sent', tabindex: '-1' }, tr('proposals.sent_title')),
    h('p', null, tr('proposals.sent_text')),
    field({
      label: tr('proposals.status_address'),
      control: address,
      body: h('div', { class: 'proposal-address' }, address, copyButton),
    }),
    email && h('p', null, tr('proposals.sent_email', { email })),
    h('div', { class: 'actions' },
      h('a', { class: 'button', href: path }, tr('proposals.open_status')),
      h('button', { type: 'button', class: 'button', onclick: reload }, tr('proposals.send_another'))));
}

export async function screen({ signal }) {
  let formToken = await openForm(signal);

  const showSent = (token, email) => {
    const panel = sentPanel(token, email);
    content.replaceChildren(panel);
    panel.querySelector('h2').focus();
  };

  const form = buildForm({
    fields: [
      typeCards(),
      textField({ name: 'title', label: tr('proposals.title'), required: true, maxlength: TITLE_MAX }),
      longText({
        name: 'body', label: tr('proposals.body'), hint: tr('proposals.body_hint'), required: true,
        max: BODY_MAX, rows: 10, hasPreview: true,
      }),
      textField({ name: 'author_name', label: tr('proposals.your_name'), maxlength: NAME_MAX, autocomplete: 'name' }),
      textField({
        name: 'author_email', type: 'email', label: tr('proposals.your_email'), hint: tr('proposals.email_hint'),
        autocomplete: 'email',
      }),
      trap(),
    ],
    submit: tr('proposals.send'),
    onSubmit: async (values) => {
      try {
        const created = await api.post('/proposals', {
          ...values, website: values.website ?? '', form_token: formToken,
        });
        release();
        showSent(created.status_token, values.author_email);
      } catch (error) {
        // The same answer means that the server does not know the token any more.
        if (error.code === 'form_too_fast') formToken = await openForm(signal);
        throw error;
      }
    },
  });
  const release = protectText(form);
  const content = h('div', { class: 'narrow proposal-page' }, h('p', null, tr('proposals.intro')), h('div', { class: 'panel' }, form));

  return { title: tr('proposals.new'), content };
}
