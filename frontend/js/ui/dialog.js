// Modal dialogs on the native <dialog>.
//
//   const saved = await openDialog({
//     title: tr('people.new'),
//     content: (close) => form,       // close(value) resolves the promise
//   });                               // Esc and the cross resolve with undefined

import { h, uniqueId } from '../lib/dom.js';
import { tr } from '../lib/i18n.js';

export function openDialog({ title, content, kind = 'dialog', canClose = () => true }) {
  return new Promise((resolve) => {
    let result;
    const close = (value) => {
      result = value;
      dialog.close();
    };
    const requestClose = async () => {
      // A request on its way cannot be taken back, so its answer has to be seen.
      if (dialog.querySelector('[type="submit"][aria-busy="true"]')) return;
      if (await canClose()) close();
    };
    const titleId = uniqueId('dialog-title');
    const dialog = h('dialog', { class: kind, 'aria-labelledby': titleId },
      h('header', { class: 'dialog-header' },
        h('h2', { id: titleId }, title),
        h('button', {
          type: 'button', class: 'icon-button', 'aria-label': tr('common.close'), onclick: requestClose,
        }, '\u00d7')),
      h('div', { class: 'dialog-body' }, content(close)));
    dialog.addEventListener('cancel', (event) => {
      if (event.target !== dialog) return;
      event.preventDefault();
      requestClose();
    });
    dialog.addEventListener('close', (event) => {
      if (event.target !== dialog) return;
      dialog.remove();
      resolve(result);
    });
    document.body.append(dialog);
    dialog.showModal();
  });
}

export function closeDialogs() {
  for (const dialog of [...document.querySelectorAll('dialog[open]')].reverse()) dialog.close();
}

// Resolves with true only when the user presses the action button.
export async function confirmDialog({ title, text, action }) {
  const answer = await openDialog({
    title,
    content: (close) => [
      h('p', null, text),
      h('div', { class: 'actions' },
        h('button', { type: 'button', class: 'button', autofocus: true, onclick: () => close(false) }, tr('common.cancel')),
        h('button', { type: 'button', class: 'button button-primary', onclick: () => close(true) }, action)),
    ],
  });
  return answer === true;
}

export const confirmLeaving = () => confirmDialog({
  title: tr('common.leave_title'),
  text: tr('common.leave_text'),
  action: tr('common.leave_action'),
});
