import { api, ApiError, errorText } from '../lib/api.js';
import { h } from '../lib/dom.js';
import { tr } from '../lib/i18n.js';
import { applyLocale, loadSession } from '../lib/session.js';
import { buildForm, textField } from '../ui/form.js';
import { signedIn } from '../ui/shell.js';

// Only our own pages: "//evil.example" would lead to another site.
const safePath = (path) => (path?.startsWith('/') && !/^\/[/\\]/.test(path) ? path : '');

export async function finishSignIn(next) {
  await loadSession();
  await applyLocale();
  await signedIn(safePath(next));
}

export async function screen({ query }) {
  const next = query.get('next');
  const failure = query.get('error');
  const step = h('section', { class: 'panel' });

  const askEmail = (value = '') => step.replaceChildren(
    h('h2', null, tr('auth.or_email')),
    buildForm({
      fields: textField({
        name: 'email', type: 'email', label: tr('auth.email'), required: true, value, autocomplete: 'email',
      }),
      submit: tr('auth.send_code'),
      onSubmit: async ({ email }) => {
        await api.post('/auth/email/request', { email });
        askCode(email);
      },
    }));

  const askCode = (email) => {
    const form = buildForm({
      fields: textField({
        name: 'code', label: tr('auth.code'), required: true, inputmode: 'numeric', pattern: '[0-9]{6}',
        maxlength: 6, autocomplete: 'one-time-code',
      }),
      submit: tr('auth.sign_in'),
      extraActions: h('button', { type: 'button', class: 'button', onclick: () => askEmail(email) }, tr('auth.other_email')),
      onSubmit: async ({ code }) => {
        await api.post('/auth/email/verify', { email, code });
        await finishSignIn(next);
      },
    });
    step.replaceChildren(h('h2', null, tr('auth.code_title')), h('p', null, tr('auth.code_sent', { email })), form);
    form.elements.code.focus();
  };

  askEmail();
  const github = `/api/auth/github/start?${new URLSearchParams({ next: safePath(next) || '/backlog' })}`;
  return {
    title: tr('auth.sign_in'),
    content: h('div', { class: 'narrow sign-in' },
      failure && h('p', { class: 'form-error', role: 'alert' }, () => errorText(new ApiError(400, { code: failure }))),
      h('a', { class: 'button button-primary', href: github }, tr('auth.github')),
      step,
      h('p', { class: 'muted' }, tr('auth.no_access')),
      h('ul', { class: 'link-list' },
        h('li', null, h('a', { href: '/proposals/new' }, tr('auth.propose'))),
        h('li', null, h('a', { href: '/admin/login' }, tr('auth.admin_link'))))),
  };
}
