// The board: columns, the cards in them and what moves the cards.

import { h } from '../../lib/dom.js';
import { createCard } from './card.js';
import { createColumn } from './column.js';
import { enableDragging } from './drag.js';
import { createMover } from './mover.js';

// The API leaves the column without a status out when it is empty, but a card may
// still be moved there.
const withNoStatus = (rows) =>
  (rows.some((row) => row.option_id === null)
    ? rows
    : [{ option_id: null, name: null, cards: { items: [], total: 0 } }, ...rows]);

const places = new Map(); // how far each board was scrolled, by project

export function createBoard({ project, status_field_id: fieldId, columns: rows }, signal) {
  const cards = new Map();
  const findColumn = (optionId) => columns.find(({ id }) => id === optionId);
  const move = createMover({ fieldId, findColumn, signal });

  const destinations = (card) => columns
    .filter((column) => column !== card.column)
    .map((column) => ({ text: column.statusName, onSelect: () => move(card, column) }));

  // Pages shift when cards move, so a page may repeat what the board already shows.
  const addCards = (tasks, column) => tasks.filter((task) => !cards.has(task.item_id)).map((task) => {
    const card = createCard(task, column, () => destinations(card));
    cards.set(task.item_id, card);
    return card;
  });

  const columns = withNoStatus(rows).map((row) =>
    createColumn(row, { path: `/projects/${project.id}/board/column`, addCards, signal }));
  const element = h('div', { class: 'board' }, columns.map((column) => column.element));
  // On a phone one column fills the screen: Back from a task returns to the same one.
  element.addEventListener('scroll', () => { if (!signal.aborted) places.set(project.id, element.scrollLeft); }, { passive: true });
  const place = places.get(project.id);
  if (place) requestAnimationFrame(() => { element.scrollLeft = place; });
  enableDragging(element, {
    cardOf: (node) => cards.get(node.dataset.item),
    columnOf: (node) => columns.find((column) => column.element.contains(node)),
    onDrop: move,
  });
  return element;
}
