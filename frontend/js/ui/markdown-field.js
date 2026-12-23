// A text area for Markdown with a switch between the text and what it will look like.
//
//   markdownField({ name: 'body', label: tr('...'), rows: 10, showImages: false })

import { h } from '../lib/dom.js';
import { tr } from '../lib/i18n.js';
import { renderMarkdown } from '../lib/markdown.js';
import { textArea } from './form.js';

// Adds the switch to a text area that is already inside its field.
export function addPreview(control, { showImages = true } = {}) {
  const editor = control.closest('.marked-field') ?? control;
  const preview = h('div', { class: 'markdown-preview', hidden: true });

  const show = (isPreview) => {
    editor.hidden = isPreview;
    preview.hidden = !isPreview;
    writeButton.setAttribute('aria-pressed', String(!isPreview));
    previewButton.setAttribute('aria-pressed', String(isPreview));
  };
  const showText = () => show(false);
  const showPreview = () => {
    preview.replaceChildren(control.value.trim()
      ? renderMarkdown(control.value, { showImages })
      : h('p', { class: 'muted' }, tr('common.preview_empty')));
    show(true);
    // The form moves the focus to a wrong field, and a hidden one cannot take it.
    control.form.addEventListener('submit', showText, { capture: true, once: true });
  };
  const modeButton = (key, isPressed, onclick) => h('button', {
    type: 'button', class: 'button button-small', 'aria-pressed': String(isPressed), onclick,
  }, tr(key));
  const writeButton = modeButton('common.write', true, showText);
  const previewButton = modeButton('common.preview', false, showPreview);

  editor.before(h('div', { class: 'switch', role: 'group', 'aria-label': tr('common.text_view') }, writeButton, previewButton));
  editor.after(preview);
}

export function markdownField({ showImages, ...props }) {
  const element = textArea(props);
  addPreview(element.querySelector('textarea'), { showImages });
  return element;
}
