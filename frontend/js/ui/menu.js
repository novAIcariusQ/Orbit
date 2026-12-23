// A button that opens a list of actions.
//
//   menuButton({ label: tr('tasks.actions'), text: '\u22ef', items: () => [
//     { text: tr('tasks.close'), onSelect: closeTask },
//     { text: 'Done', isCurrent: true, onSelect: ... },
//   ] })

import { h } from '../lib/dom.js';

const GAP = 4;

function place(list, button) {
  const anchor = button.getBoundingClientRect();
  const box = list.getBoundingClientRect();
  const left = Math.min(anchor.left, innerWidth - box.width - GAP);
  const fitsBelow = anchor.bottom + GAP + box.height <= innerHeight;
  const top = fitsBelow ? anchor.bottom + GAP : anchor.top - GAP - box.height;
  list.style.left = `${Math.max(GAP, left)}px`;
  list.style.top = `${Math.max(GAP, top)}px`;
}

function moveFocus(event, list) {
  const items = [...list.querySelectorAll('button')];
  const at = items.indexOf(document.activeElement);
  const next = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: items.length - 1 }[event.key];
  if (next === undefined) return;
  event.preventDefault();
  items.at(next % items.length)?.focus();
}

export function menuButton({ label, text, items, className = 'button' }) {
  const button = h('button', {
    type: 'button', class: className, 'aria-label': label, 'aria-haspopup': 'menu', 'aria-expanded': 'false',
  }, text);

  button.addEventListener('click', (event) => {
    event.preventDefault();
    event.stopPropagation();
    const list = h('div', { class: 'menu', role: 'menu', popover: 'auto' }, items().map((item) =>
      h('button', {
        type: 'button',
        role: item.isCurrent === undefined ? 'menuitem' : 'menuitemradio',
        'aria-checked': item.isCurrent === undefined ? null : String(item.isCurrent),
        onclick: () => { list.hidePopover(); item.onSelect(); },
      }, item.text)));
    list.addEventListener('keydown', (keyEvent) => moveFocus(keyEvent, list));
    list.addEventListener('toggle', ({ newState }) => {
      button.setAttribute('aria-expanded', String(newState === 'open'));
      if (newState === 'closed') list.remove();
    });
    button.after(list);
    list.showPopover();
    place(list, button);
    (list.querySelector('[aria-checked="true"]') ?? list.querySelector('button'))?.focus();
  });
  return button;
}
