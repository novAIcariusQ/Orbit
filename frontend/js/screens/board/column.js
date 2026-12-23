// One status: a heading with the number of cards and a list that loads more of them
// when the user nears its end.

import { api, errorText } from '../../lib/api.js';
import { h, uniqueId } from '../../lib/dom.js';
import { t, tr } from '../../lib/i18n.js';
import { toast } from '../../ui/toast.js';

const LOAD_AHEAD = '600px';

export function createColumn({ option_id: id, name, cards: firstPage }, { path, addCards, signal }) {
  const { page_size: pageSize } = firstPage;
  const statusName = () => name ?? t('board.no_status');
  const titleId = uniqueId('column');
  const count = h('p', { class: 'board-count' });
  const empty = h('p', { class: 'muted' }, tr('board.empty'));
  const list = h('ul', { class: 'board-cards' });
  const more = h('button', { type: 'button', class: 'button', onclick: loadMore }, tr('board.load_more'));
  const scroller = h('div', { class: 'board-scroller' }, empty, list, more);
  const element = h('section', { class: 'board-column', 'aria-labelledby': titleId },
    h('header', null, h('h2', { id: titleId }, statusName), count), scroller);
  const nearEnd = new IntersectionObserver(
    ([entry]) => { if (entry.isIntersecting) loadMore(); },
    { root: scroller, rootMargin: LOAD_AHEAD },
  );
  let total;

  function setTotal(value) {
    total = value;
    count.replaceChildren(h('span', null, tr('board.cards', { count: total })));
    empty.hidden = total > 0;
    element.hidden = id === null && total === 0;
  }

  function append(tasks) {
    const cards = addCards(tasks, column);
    list.append(...cards.map((card) => card.element));
    return cards;
  }

  function finish() {
    nearEnd.disconnect();
    more.hidden = true;
    setTotal(list.childElementCount);
  }

  // Cards that moved away shift the pages, so the next one follows from the number of
  // cards here. It brings nothing new while a move is still on its way to the server.
  async function loadNext() {
    for (let page = Math.floor(list.childElementCount / pageSize) + 1; ; page += 1) {
      const result = await api.get(path, { query: { option_id: id, page, page_size: pageSize }, signal });
      const added = append(result.items);
      const isLast = page * pageSize >= result.total;
      if (isLast) finish();
      if (isLast || added.length) return added;
    }
  }

  async function loadMore() {
    if (more.disabled) return;
    const hadFocus = document.activeElement === more;
    more.disabled = true;
    // Observing anew reports the button again if it is still in sight. After a failure
    // that would repeat the request at once, so then the button waits for the user.
    nearEnd.unobserve(more);
    try {
      const [first] = await loadNext();
      if (hadFocus) first?.element.querySelector('a').focus();
      if (!more.hidden) nearEnd.observe(more);
    } catch (error) {
      if (error.name !== 'AbortError') toast(errorText(error), { isError: true });
    } finally {
      more.disabled = false;
    }
  }

  const column = {
    id,
    statusName,
    element,
    positionOf: (card) => [...list.children].indexOf(card.element),
    put(card, position) {
      list.insertBefore(card.element, list.children[position] ?? null);
      setTotal(total + 1);
    },
    release: () => setTotal(total - 1),
  };

  append(firstPage.items);
  setTotal(firstPage.total);
  if (list.childElementCount < total) nearEnd.observe(more);
  else more.hidden = true;
  return column;
}
