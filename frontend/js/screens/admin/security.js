// The administrator's own password and the second factor.

import { api, ApiError } from '../../lib/api.js';
import { h, svg } from '../../lib/dom.js';
import { t, tr } from '../../lib/i18n.js';
import { currentUser, loadSession } from '../../lib/session.js';
import { openDialog } from '../../ui/dialog.js';
import { buildForm, textField } from '../../ui/form.js';
import { toast } from '../../ui/toast.js';
import { qrcode } from '../../../vendor/qrcode.js';
import { intro, requestButton } from './parts.js';

const PASSWORD_LENGTH = 12;
const QUIET_ZONE = 4;

const passwordField = (props) => textField({ type: 'password', required: true, maxlength: 200, ...props });

// The shared text of this error speaks of a login, which these forms do not ask for.
async function withPassword(request) {
  try {
    await request;
  } catch (error) {
    if (error.code !== 'bad_credentials') throw error;
    throw new ApiError(error.status, { ...error.payload, code: 'wrong_password' });
  }
}

const passwordPanel = () => h('section', { class: 'panel' },
  h('h2', null, tr('admin.security.password_title')),
  buildForm({
    fields: [
      passwordField({
        name: 'current_password', label: tr('admin.security.current_password'), autocomplete: 'current-password',
      }),
      passwordField({
        name: 'new_password', label: tr('admin.security.new_password'),
        hint: tr('admin.security.new_password_hint', { count: PASSWORD_LENGTH }),
        minlength: PASSWORD_LENGTH, autocomplete: 'new-password',
      }),
      passwordField({ name: 'repeat', label: tr('admin.security.repeat'), autocomplete: 'new-password' }),
    ],
    submit: tr('admin.security.change_password'),
    onSubmit: async ({ repeat, ...values }, form) => {
      if (repeat !== values.new_password) throw new ApiError(422, { code: 'passwords_differ', field: 'repeat' });
      await withPassword(api.post('/auth/admin/password', values));
      form.reset();
      toast(t('admin.security.password_changed'));
    },
  }));

function qrImage(text) {
  const code = qrcode(0, 'M');
  code.addData(text);
  code.make();
  const size = code.getModuleCount();
  const cells = Array.from({ length: size * size }, (_, index) => [index % size, Math.floor(index / size)]);
  const dark = cells.filter(([x, y]) => code.isDark(y, x)).map(([x, y]) => `M${x} ${y}h1v1h-1z`).join('');
  const side = size + 2 * QUIET_ZONE;
  return svg('svg', {
    class: 'qr', role: 'img', 'aria-label': tr('admin.security.qr'), viewBox: `${-QUIET_ZONE} ${-QUIET_ZONE} ${side} ${side}`,
  }, svg('path', { d: dark }));
}

const inGroups = (secret) => secret.match(/.{1,4}/g).join(' ');

function totpPanel() {
  const step = h('div', { class: 'totp-step' });

  async function finish(message) {
    await loadSession();
    showState();
    step.querySelector('button').focus();
    toast(t(message));
  }

  async function setUp() {
    const { secret, otpauth_uri: uri } = await api.post('/auth/admin/totp');
    const form = buildForm({
      fields: textField({
        name: 'code', label: tr('auth.totp'), required: true, inputmode: 'numeric', pattern: '[0-9]{6}', maxlength: 6,
        autocomplete: 'one-time-code',
      }),
      submit: tr('admin.security.confirm'),
      extraActions: h('button', {
        type: 'button', class: 'button', onclick: () => { showState(); step.querySelector('button').focus(); },
      }, tr('common.cancel')),
      onSubmit: async ({ code }) => {
        await api.post('/auth/admin/totp/enable', { code });
        await finish('admin.security.totp_enabled');
      },
    });
    step.replaceChildren(
      h('p', null, tr('admin.security.scan')),
      qrImage(uri),
      h('p', null, tr('admin.security.by_hand'), ' ', h('code', { class: 'totp-secret' }, inGroups(secret))),
      h('p', null, tr('admin.security.enter_code')),
      form);
    form.elements.code.focus({ preventScroll: true });
  }

  async function turnOff() {
    const isOff = await openDialog({
      title: tr('admin.security.turn_off'),
      content: (close) => [
        h('p', null, tr('admin.security.turn_off_text')),
        buildForm({
          fields: passwordField({
            name: 'password', label: tr('auth.password'), autocomplete: 'current-password', autofocus: true,
          }),
          submit: tr('admin.security.turn_off'),
          onSubmit: async (values) => {
            await withPassword(api.post('/auth/admin/totp/disable', values));
            close(true);
          },
        }),
      ],
    });
    if (isOff) await finish('admin.security.totp_disabled');
  }

  function showState() {
    const isOn = currentUser().totp_enabled;
    step.replaceChildren(
      h('p', null, isOn
        ? h('span', { class: 'badge badge-solid' }, tr('admin.security.on'))
        : h('span', { class: 'badge badge-faint' }, tr('admin.security.off')),
      ' ', tr(isOn ? 'admin.security.on_text' : 'admin.security.off_text')),
      h('div', { class: 'actions' }, isOn
        ? requestButton({ text: tr('admin.security.turn_off'), className: 'button', run: turnOff })
        : requestButton({ text: tr('admin.security.turn_on'), className: 'button button-primary', run: setUp })));
  }

  showState();
  return h('section', { class: 'panel' }, h('h2', null, tr('admin.security.totp_title')), step);
}

export async function tab() {
  if (!currentUser().has_password) return { content: intro(tr('admin.security.no_password')) };
  return { content: h('div', { class: 'admin-security' }, passwordPanel(), totpPanel()) };
}
