// The people directory.

import { api, errorText } from '../lib/api.js';
import { h } from '../lib/dom.js';
import { t, tr } from '../lib/i18n.js';
import { currentQuery, navigate } from '../lib/router.js';
import { isAdmin } from '../lib/session.js';
import { announce } from '../ui/announcer.js';
import { pager } from '../ui/pager.js';
import { emptyState, errorState } from '../ui/states.js';
import { toast } from '../ui/toast.js';
import { createFilters } from './people/filters.js';
import { openPersonForm } from './people/form.js';
import { peopleTable } from './people/table.js';

const PARAMETERS = ['q', 'source', 'department', 'page'];

function addressWith(changes) {
  const query = currentQuery();
  for (const [name, value] of Object.entries(changes)) {
    if (value) query.set(name, value);
    else query.delete(name);
  }
  return query.size ? `/people?${query}` : '/people';
}

const load = (query, signal) => api.get('/people', {
  query: Object.fromEntries(PARAMETERS.map((name) => [name, query.get(name)])), signal,
});

function nobody(query) {
  if (!PARAMETERS.some((name) => query.has(name))) {
    return emptyState(tr('people.empty_title'), tr('people.empty_text'));
  }
  return emptyState(tr('people.nobody_title'), tr('people.nobody_text'),
    h('a', { class: 'button', href: '/people' }, tr('people.show_everyone')));
}

const drawPage = (page, query) => [
  h('p', { class: 'muted people-count', tabindex: '-1' }, tr('people.count', { count: page.total })),
  page.items.length ? peopleTable(page.items) : nobody(query),
  pager(page, (number) => addressWith({ page: number > 1 && number })),
].filter(Boolean);

export async function screen({ query, signal }) {
  const [first, departments] = await Promise.all([
    load(query, signal), api.get('/people/departments', { signal }),
  ]);
  const results = h('div', { class: 'people-results' }, drawPage(first, query));
  let loads = 0;

  const filters = createFilters({
    departments,
    onChange: (name, value) => {
      // The delayed search may fire after the user has left the screen.
      if (signal.aborted || value === (currentQuery().get(name) ?? '')) return;
      navigate(addressWith({ [name]: value, page: null }), { replace: name === 'q' });
    },
  });

  async function update({ query: next }) {
    const mine = (loads += 1);
    filters.sync();
    results.setAttribute('aria-busy', 'true');
    let drawn;
    let message;
    try {
      const page = await load(next, signal);
      drawn = drawPage(page, next);
      message = t('people.count', { count: page.total });
    } catch (error) {
      if (error.name === 'AbortError') return;
      drawn = [errorState(error, () => update({ query: currentQuery() }))];
      message = errorText(error);
    }
    if (mine !== loads) return;
    results.removeAttribute('aria-busy');
    results.replaceChildren(...drawn);
    const count = results.querySelector('.people-count');
    if (count && document.activeElement === document.body) {
      // The link that was pressed is gone: go on from the top of the new page.
      scrollTo(0, 0);
      count.focus({ preventScroll: true });
    } else announce(message);
  }

  async function create() {
    const person = await openPersonForm({ departments });
    if (!person) return;
    toast(t('people.created', { name: person.name }));
    navigate(`/people/${person.id}`);
  }

  return {
    title: tr('nav.people'),
    actions: isAdmin()
      && h('button', { type: 'button', class: 'button button-primary', onclick: create }, tr('people.new')),
    content: h('div', { class: 'people' }, filters.element, results),
    update,
  };
}
