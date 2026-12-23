// Changing the status of a card. The card moves at once and the server follows.

import { api, errorText } from '../../lib/api.js';
import { t } from '../../lib/i18n.js';
import { announce } from '../../ui/announcer.js';
import { toast } from '../../ui/toast.js';

function place(card, column, position) {
  card.column.release();
  card.column = column;
  column.put(card, position);
}

function focusOn(card) {
  card.menu.focus({ preventScroll: true });
  card.element.scrollIntoView({ block: 'nearest', inline: 'nearest' });
}

function takeBack(card, error) {
  const hadFocus = card.element.contains(document.activeElement);
  place(card, card.saved, card.position);
  if (hadFocus) focusOn(card);
  const status = card.saved.statusName();
  toast(t('board.returned', { title: card.title, status, reason: errorText(error) }), { isError: true });
}

export function createMover(fieldId) {
  // One request at a time for a card: two at once may arrive in the wrong order. A
  // status chosen in the meantime is sent next, and only the last one counts.
  async function save(card) {
    if (card.isSaving) return;
    card.isSaving = true;
    while (card.column !== card.saved) {
      const target = card.column;
      try {
        await api.patch(`/project-items/${card.id}`, { field_id: fieldId, value: target.id });
        card.saved = target;
        card.position = 0;
        if (card.column === target) {
          announce(t('board.moved', { title: card.title, status: target.statusName() }));
        }
      } catch (error) {
        if (card.column === target) takeBack(card, error);
      }
    }
    card.isSaving = false;
  }

  return (card, column) => {
    if (card.column === card.saved) card.position = card.column.positionOf(card);
    place(card, column, 0);
    focusOn(card);
    save(card);
  };
}
