// A text area with a character counter and, for Markdown, a preview.
//
// Too long a text stays in the field with a message: `maxlength` would cut the end
// of a pasted text without a word.

import { h, uniqueId } from '../../lib/dom.js';
import { t, tr } from '../../lib/i18n.js';
import { field } from '../../ui/form.js';
import { addPreview } from '../../ui/markdown-field.js';

export function longText({ label, hint, max, hasPreview = false, ...props }) {
  const control = h('textarea', props);
  const lengthText = () => t('proposals.length', { count: control.value.length, max });
  const counter = h('p', { class: 'field-hint long-text-counter', id: uniqueId('counter') }, lengthText);

  control.addEventListener('input', () => {
    const isOver = control.value.length > max;
    counter.firstChild.data = lengthText();
    counter.classList.toggle('is-over', isOver);
    control.setCustomValidity(isOver ? t('proposals.too_long', { max }) : '');
  });

  const element = field({ label, hint, control, body: [control, counter] });
  // The text comes from a stranger: see renderMarkdown.
  if (hasPreview) addPreview(control, { showImages: false });
  control.dataset.hint = [control.dataset.hint, counter.id].filter(Boolean).join(' ');
  control.setAttribute('aria-describedby', control.dataset.hint);
  return element;
}
