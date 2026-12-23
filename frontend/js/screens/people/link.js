// Joins a card added by hand with the card of a GitHub member. Resolves with the
// resulting person, whose id differs from the one that was linked.

import { api } from '../../lib/api.js';
import { h } from '../../lib/dom.js';
import { tr } from '../../lib/i18n.js';
import { openDialog } from '../../ui/dialog.js';
import { buildForm, textField } from '../../ui/form.js';

export const openGithubLink = (person) => openDialog({
  title: tr('people.link.title'),
  content: (close) => [
    h('p', null, tr('people.link.text', { name: person.name })),
    h('p', null, h('strong', null, tr('people.link.warning'))),
    buildForm({
      fields: textField({
        name: 'github_login', label: tr('people.link.login'), hint: tr('people.link.hint'), required: true,
        maxlength: 39, pattern: '[A-Za-z0-9][A-Za-z0-9\\-]*', autocapitalize: 'none', spellcheck: 'false',
      }),
      submit: tr('people.link.action'),
      extraActions: h('button', { type: 'button', class: 'button', onclick: () => close() }, tr('common.cancel')),
      onSubmit: async (values) => close(await api.post(`/people/${person.id}/github`, values)),
    }),
  ],
});
