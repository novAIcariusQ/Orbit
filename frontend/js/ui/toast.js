// Short confirmations: toast(t('tasks.saved')). Errors that need a decision belong
// next to the form or in a dialog, not here.

import { h } from '../lib/dom.js';
import { tr } from '../lib/i18n.js';
import { announce, topLayer } from './announcer.js';

const VISIBLE_TIME = 5000;
const stack = h('div', { class: 'toasts', popover: 'manual' });

// Outside the top dialog the stack could be seen but not closed, so it moves into the
// dialog and leaves it when that closes.
function raise() {
  if (!stack.childElementCount) return;
  const layer = topLayer();
  if (stack.parentElement !== layer) {
    layer.append(stack);
    layer.addEventListener('close', raise, { once: true });
  }
  // Reopening puts the stack above a menu opened in the meantime.
  if (stack.matches(':popover-open')) stack.hidePopover();
  stack.showPopover();
}

export function toast(text, { isError = false } = {}) {
  let focusedBefore = null;
  const close = () => {
    const hadFocus = item.contains(document.activeElement);
    item.remove();
    if (!stack.childElementCount) stack.hidePopover();
    if (hadFocus) focusedBefore?.focus();
  };
  const item = h('div', { class: isError ? 'toast toast-error' : 'toast' },
    h('p', null, text),
    h('button', { type: 'button', class: 'icon-button', 'aria-label': tr('common.close'), onclick: close }, '\u00d7'));
  let timer = setTimeout(close, VISIBLE_TIME);
  item.addEventListener('focusin', ({ relatedTarget }) => { focusedBefore = relatedTarget; });
  // Reading or reaching for the button stops the clock.
  for (const name of ['pointerenter', 'focusin']) item.addEventListener(name, () => clearTimeout(timer));
  for (const name of ['pointerleave', 'focusout']) {
    item.addEventListener(name, () => { clearTimeout(timer); timer = setTimeout(close, VISIBLE_TIME); });
  }
  // A new confirmation replaces the last one: a pile of them would cover the page on a phone.
  if (!isError) stack.querySelector('.toast:not(.toast-error)')?.remove();
  stack.append(item);
  raise();
  announce(text);
}
