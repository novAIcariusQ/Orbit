// Polite live regions. Screen readers miss a message that arrives together with its
// region, so the page has one from the start. A modal dialog silences everything
// outside it and gets a region of its own.

import { h } from '../lib/dom.js';

const DELAY = 150;

// Where the user can hear and press things now: the last dialog opened, or the page.
export const topLayer = () => [...document.querySelectorAll('dialog:modal')].at(-1) ?? document.body;

function regionOf(layer) {
  const existing = layer.querySelector(':scope > [role="status"]');
  if (existing) return existing;
  const region = h('div', { class: 'visually-hidden', role: 'status' });
  layer.append(region);
  return region;
}

export const installAnnouncer = () => regionOf(document.body);

export function announce(text) {
  // Emptying first makes the same message audible twice in a row.
  regionOf(topLayer()).textContent = '';
  // The dialog may close in the meantime: look for the place again.
  setTimeout(() => { regionOf(topLayer()).textContent = text; }, DELAY);
}
