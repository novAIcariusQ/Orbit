// What a screen shows instead of data.

import { errorText } from '../lib/api.js';
import { h } from '../lib/dom.js';
import { tr } from '../lib/i18n.js';

export const loadingState = () =>
  h('p', { class: 'state state-loading' }, tr('common.loading'));

// `action` is an optional button or link: an empty screen should offer a next step.
export const emptyState = (title, text, action) =>
  h('div', { class: 'state' }, h('h2', null, title), text && h('p', null, text), action);

// The heading above says that something failed; this says what and offers a retry.
export const errorState = (error, retry) =>
  h('div', { class: 'state' },
    h('p', null, () => errorText(error)),
    error.status === 404
      ? h('a', { class: 'button', href: '/' }, tr('common.home'))
      : h('button', { type: 'button', class: 'button', onclick: retry }, tr('common.retry')));
