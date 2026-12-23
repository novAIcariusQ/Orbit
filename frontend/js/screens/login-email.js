// The address from the sign-in mail. The user presses a button because mail
// scanners open links too, and a token works only once.

import { api } from '../lib/api.js';
import { h } from '../lib/dom.js';
import { tr } from '../lib/i18n.js';
import { buildForm } from '../ui/form.js';
import { finishSignIn } from './login.js';

export async function screen({ query }) {
  return {
    title: tr('auth.link_title'),
    content: h('div', { class: 'narrow panel' }, buildForm({
      fields: h('p', null, tr('auth.link_text')),
      submit: tr('auth.sign_in'),
      extraActions: h('a', { class: 'button', href: '/login' }, tr('auth.link_failed')),
      onSubmit: async () => {
        await api.post('/auth/email/verify', { token: query.get('token') ?? '' });
        await finishSignIn();
      },
    })),
  };
}
