import { api } from '../lib/api.js';
import { h } from '../lib/dom.js';
import { tr } from '../lib/i18n.js';
import { buildForm, textField } from '../ui/form.js';
import { finishSignIn } from './login.js';

export async function screen({ query }) {
  const totp = textField({
    name: 'totp_code', label: tr('auth.totp'), inputmode: 'numeric', pattern: '[0-9]{6}', maxlength: 6,
    autocomplete: 'one-time-code', required: true, disabled: true,
  });
  totp.hidden = true;

  const form = buildForm({
    fields: [
      textField({ name: 'login', label: tr('auth.login'), required: true, autocomplete: 'username', autocapitalize: 'none' }),
      textField({ name: 'password', type: 'password', label: tr('auth.password'), required: true, autocomplete: 'current-password' }),
      totp,
    ],
    submit: tr('auth.sign_in'),
    onSubmit: async (values) => {
      try {
        await api.post('/auth/admin/login', values);
      } catch (error) {
        if (error.code !== 'totp_required') throw error;
        // The password was right: ask for the second factor and send both again.
        totp.hidden = false;
        form.elements.totp_code.disabled = false;
        form.elements.totp_code.focus();
        return;
      }
      await finishSignIn(query.get('next'));
    },
  });
  return { title: tr('auth.admin_title'), content: h('div', { class: 'narrow panel' }, form) };
}
