// Administration: a row of tabs. The module of a tab is loaded when it is opened.
//
//   export async function tab({ query, signal }) {
//     return {
//       content: element,
//       update(query) {},   // optional: take a new address without a rebuild
//     };
//   }

import { ApiError } from '../lib/api.js';
import { h } from '../lib/dom.js';
import { tr } from '../lib/i18n.js';
import { reload } from '../lib/router.js';
import { errorState } from '../ui/states.js';

const TABS = {
  access: () => import('./admin/access.js'),
  github: () => import('./admin/github.js'),
  links: () => import('./admin/links.js'),
  relations: () => import('./admin/relations.js'),
  audit: () => import('./admin/audit.js'),
  security: () => import('./admin/security.js'),
};
const NAMES = Object.keys(TABS);

const nameOf = (params) => params.tab ?? NAMES[0];

function tabRow(current) {
  const links = NAMES.map((name) => h('a', {
    href: `/admin/${name}`, 'aria-current': name === current ? 'page' : null,
  }, tr(`admin.tabs.${name}`)));
  const row = h('nav', { class: 'admin-tabs', 'aria-label': tr('admin.sections') }, links);
  // On a phone the row is wider than the screen. It gets its size once it is in the page.
  requestAnimationFrame(() => {
    const link = links[NAMES.indexOf(current)];
    row.scrollLeft = link.offsetLeft - (row.clientWidth - link.offsetWidth) / 2;
  });
  return row;
}

// A tab that fails keeps the row, so the other tabs stay within reach.
async function openTab(name, context) {
  try {
    const module = await TABS[name]();
    return await module.tab(context);
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    return { content: errorState(error, reload) };
  }
}

export async function screen({ params, query, signal }) {
  const name = nameOf(params);
  if (!NAMES.includes(name)) throw new ApiError(404, { code: 'missing_page' });
  const { content, update } = await openTab(name, { query, signal });
  return {
    title: tr(`admin.tabs.${name}`),
    content: h('div', { class: 'admin' }, tabRow(name), content),
    update: (next) => (update && nameOf(next.params) === name ? update(next.query) : false),
  };
}
