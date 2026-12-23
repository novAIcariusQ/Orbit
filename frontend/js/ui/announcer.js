// One polite live region for the whole page. It exists before anything is said,
// otherwise screen readers miss the first message.

import { h } from '../lib/dom.js';

const region = h('div', { class: 'visually-hidden', role: 'status' });
const DELAY = 150;

export const installAnnouncer = () => document.body.append(region);

export function announce(text) {
  // Emptying first makes the same message audible twice in a row.
  region.textContent = '';
  setTimeout(() => {
    // A modal dialog makes the rest of the page silent, so speak from inside it.
    (document.querySelector('dialog:modal') ?? document.body).append(region);
    region.textContent = text;
  }, DELAY);
}
