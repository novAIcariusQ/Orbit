// What a screen shows instead of data.

import { errorText } from '../lib/api.js';
import { h } from '../lib/dom.js';
import { t, tr } from '../lib/i18n.js';

export const loadingState = () =>
  h('p', { class: 'state state-loading' }, tr('common.loading'));

// `action` is an optional button or link: an empty screen should offer a next step.
export const emptyState = (title, text, action) =>
  h('div', { class: 'state' }, h('h2', null, title), text && h('p', null, text), action);

// 422 while loading means a mangled address: an id that cannot exist.
export const isMissing = (error) => error.status === 404 || error.status === 422;

// The heading above says that something failed; this says what and offers a retry.
export const errorState = (error, retry) =>
  h('div', { class: 'state' },
    h('p', null, () => (error.status === 422 ? t('errors.not_found') : errorText(error))),
    isMissing(error)
      ? h('a', { class: 'button', href: '/' }, tr('common.home'))
      : h('button', { type: 'button', class: 'button', onclick: retry }, tr('common.retry')));
