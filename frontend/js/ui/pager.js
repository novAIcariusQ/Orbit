// Page navigation as links, so pages can be opened in a tab and shared.
//
//   pager(page, (number) => `/people?page=${number}`)

import { h } from '../lib/dom.js';
import { tr } from '../lib/i18n.js';

export function pager({ page, page_size: size, total }, addressOf) {
  const last = Math.max(1, Math.ceil(total / size));
  if (last === 1) return null;
  const step = (target, key) => (target >= 1 && target <= last
    ? h('a', { class: 'button', href: addressOf(target), rel: key === 'previous' ? 'prev' : 'next' }, tr(`common.${key}`))
    : h('span', { class: 'button', 'aria-disabled': 'true' }, tr(`common.${key}`)));
  return h('nav', { class: 'pager', 'aria-label': tr('common.pages') },
    step(page - 1, 'previous'),
    h('span', { class: 'pager-position' }, tr('common.page_of', { page, last })),
    step(page + 1, 'next'));
}
