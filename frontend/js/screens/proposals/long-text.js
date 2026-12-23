// A text area with a character counter and, for Markdown, a preview.
//
// Too long a text stays in the field with a message: `maxlength` would cut the end
// of a pasted text without a word.

import { h, uniqueId } from '../../lib/dom.js';
import { t, tr } from '../../lib/i18n.js';
import { renderMarkdown } from '../../lib/markdown.js';
import { field } from '../../ui/form.js';

function previewParts(control) {
  const preview = h('div', { class: 'long-text-preview', hidden: true });
  const show = (isPreview) => {
    control.hidden = isPreview;
    preview.hidden = !isPreview;
    textButton.setAttribute('aria-pressed', String(!isPreview));
    previewButton.setAttribute('aria-pressed', String(isPreview));
  };
  const showText = () => show(false);
  const showPreview = () => {
    preview.replaceChildren(control.value.trim()
      ? renderMarkdown(control.value, { showImages: false })
      : h('p', { class: 'muted' }, tr('proposals.preview_empty')));
    show(true);
    // The form moves the focus to a wrong field, and a hidden one cannot take it.
    control.form.addEventListener('submit', showText, { capture: true, once: true });
  };
  const modeButton = (key, isPressed, onclick) =>
    h('button', { type: 'button', class: 'button button-small', 'aria-pressed': String(isPressed), onclick }, tr(key));
  const textButton = modeButton('proposals.write', true, showText);
  const previewButton = modeButton('proposals.preview', false, showPreview);
  return {
    preview,
    modes: h('div', { class: 'switch long-text-modes', role: 'group', 'aria-label': tr('proposals.view') }, textButton, previewButton),
  };
}

export function longText({ label, hint, max, hasPreview = false, ...props }) {
  const control = h('textarea', props);
  const { modes, preview } = hasPreview ? previewParts(control) : {};
  const lengthText = () => t('proposals.length', { count: control.value.length, max });
  const counter = h('p', { class: 'field-hint long-text-counter', id: uniqueId('counter') }, lengthText);

  control.addEventListener('input', () => {
    const isOver = control.value.length > max;
    counter.firstChild.data = lengthText();
    counter.classList.toggle('is-over', isOver);
    control.setCustomValidity(isOver ? t('proposals.too_long', { max }) : '');
  });

  const element = field({ label, hint, control, body: [modes, control, preview, counter] });
  control.dataset.hint = [control.dataset.hint, counter.id].filter(Boolean).join(' ');
  control.setAttribute('aria-describedby', control.dataset.hint);
  return element;
}
