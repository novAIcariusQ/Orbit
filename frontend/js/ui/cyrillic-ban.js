// The Cyrillic ban in the browser. It listens on the whole document, so every
// field is covered without asking for it, including fields added later.
//
// Typed characters are stopped before they appear. Everything that cannot be
// stopped (paste with mixed text, phone keyboards, autofill, drag and drop) is
// cleaned right after, before the browser paints. Only the inserted part is
// cleaned: Cyrillic imported from GitHub stays until the user removes it.

import { cleanInsertion, hasCyrillic, removeCyrillic } from '../lib/cyrillic.js';
import { h } from '../lib/dom.js';
import { t, tr } from '../lib/i18n.js';
import { announce } from './announcer.js';

const HINT_TIME = 6000;

const isTextField = (target) =>
  target instanceof HTMLTextAreaElement
  || (target instanceof HTMLInputElement && typeof target.value === 'string'
    && !['checkbox', 'radio', 'file', 'button', 'submit'].includes(target.type));

const lastValues = new WeakMap();
const hints = new WeakMap();

function showHint(field) {
  clearTimeout(hints.get(field)?.timer);
  const hint = hints.get(field)?.element
    ?? h('p', { class: 'field-problem' }, tr('errors.cyrillic_not_allowed'));
  if (!hint.isConnected) {
    const wrapper = field.closest('.field');
    if (wrapper) wrapper.append(hint);
    else field.after(hint);
    announce(t('errors.cyrillic_not_allowed'));
  }
  hints.set(field, { element: hint, timer: setTimeout(() => hint.remove(), HINT_TIME) });
}

function onBeforeInput(event) {
  const field = event.target;
  if (!isTextField(field)) return;
  lastValues.set(field, field.value);
  if (event.cancelable && event.data && hasCyrillic(event.data) && !removeCyrillic(event.data)) {
    event.preventDefault();
    showHint(field);
  }
}

function onInput(event) {
  const field = event.target;
  if (!isTextField(field) || !hasCyrillic(field.value)) return;
  const { value, caret, changed } = cleanInsertion(lastValues.get(field) ?? '', field.value);
  if (!changed) return;
  field.value = value;
  lastValues.set(field, value);
  // E-mail and number fields have no caret position to restore.
  if (field.selectionStart !== null) field.setSelectionRange(caret, caret);
  showHint(field);
}

export function installCyrillicBan() {
  // Capture phase: screens only ever see the cleaned value.
  document.addEventListener('beforeinput', onBeforeInput, true);
  document.addEventListener('input', onInput, true);
  document.addEventListener('focusin', ({ target }) => {
    if (isTextField(target)) lastValues.set(target, target.value);
  });
}
