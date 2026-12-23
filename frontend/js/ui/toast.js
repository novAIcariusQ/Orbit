// Short confirmations: toast(t('tasks.saved')). Errors that need a decision belong
// next to the form or in a dialog, not here.

import { h } from '../lib/dom.js';
import { tr } from '../lib/i18n.js';
import { announce } from './announcer.js';

const VISIBLE_TIME = 5000;
let stack = null;

function raise() {
  stack ??= h('div', { class: 'toasts', popover: 'manual' });
  if (!stack.isConnected) document.body.append(stack);
  // Reopening puts the stack above a dialog opened in the meantime.
  if (stack.matches(':popover-open')) stack.hidePopover();
  stack.showPopover();
}

export function toast(text, { isError = false } = {}) {
  const close = () => {
    item.remove();
    if (!stack.childElementCount) stack.hidePopover();
  };
  const item = h('div', { class: isError ? 'toast toast-error' : 'toast' },
    h('p', null, text),
    h('button', { type: 'button', class: 'icon-button', 'aria-label': tr('common.close'), onclick: close }, '\u00d7'));
  let timer = setTimeout(close, VISIBLE_TIME);
  // Reading or reaching for the button stops the clock.
  for (const name of ['pointerenter', 'focusin']) item.addEventListener(name, () => clearTimeout(timer));
  for (const name of ['pointerleave', 'focusout']) {
    item.addEventListener(name, () => { clearTimeout(timer); timer = setTimeout(close, VISIBLE_TIME); });
  }
  raise();
  // A new confirmation replaces the last one: a pile of them would cover the page on a phone.
  if (!isError) stack.querySelector('.toast:not(.toast-error)')?.remove();
  stack.append(item);
  announce(text);
}
