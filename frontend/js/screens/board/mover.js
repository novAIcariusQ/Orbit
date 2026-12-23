// Changing the status of a card. The card moves at once and the server follows.

import { api, errorText } from '../../lib/api.js';
import { t } from '../../lib/i18n.js';
import { reload } from '../../lib/router.js';
import { announce } from '../../ui/announcer.js';
import { toast } from '../../ui/toast.js';

const saves = new Map(); // moves on their way, by task

// A task opened right after its card was moved has to wait for the new status.
export const moveSaved = (taskId) => saves.get(taskId);

function place(card, column, position) {
  card.column.release();
  card.column = column;
  column.put(card, position);
}

function focusOn(card) {
  card.menu.focus({ preventScroll: true });
  card.element.scrollIntoView({ block: 'nearest', inline: 'nearest' });
}

function takeBack(card) {
  const hadFocus = card.element.contains(document.activeElement);
  place(card, card.saved, card.position);
  if (hadFocus) focusOn(card);
}

// `findColumn` takes the id of a status, or null; `signal` aborts when the board is left.
export function createMover({ fieldId, findColumn, signal }) {
  // The status from GitHub wins, also over one chosen here meanwhile: the user chose it
  // without knowing. Returns false when the board has no such column.
  function follow(card, task) {
    const { values, fields } = task.project_items.find(({ id }) => id === card.id);
    const { options } = fields.find(({ id }) => id === fieldId);
    const optionId = values[fieldId] ?? null;
    const column = findColumn(optionId);
    const status = column?.statusName() ?? options.find(({ id }) => id === optionId).name;
    toast(t('board.changed', { title: card.title, status }), { isError: true });
    if (!column) {
      if (!signal.aborted) reload();
      return false;
    }
    card.saved = column;
    card.position = 0;
    takeBack(card);
    return true;
  }

  // One request at a time for a card: two at once may arrive in the wrong order. A
  // status chosen in the meantime is sent next, and only the last one counts.
  async function save(card) {
    card.isSaving = true;
    while (card.column !== card.saved) {
      const target = card.column;
      try {
        await api.patch(`/project-items/${card.id}`, {
          field_id: fieldId, value: target.id, expected_value: card.saved.id,
        });
        card.saved = target;
        card.position = 0;
        if (card.column === target) {
          announce(t('board.moved', { title: card.title, status: target.statusName() }));
        }
      } catch (error) {
        if (error.code === 'conflict') {
          if (!follow(card, error.payload.current)) return;
        } else if (card.column === target) {
          takeBack(card);
          const status = card.saved.statusName();
          toast(t('board.returned', { title: card.title, status, reason: errorText(error) }), { isError: true });
        }
      }
    }
    card.isSaving = false;
  }

  return (card, column) => {
    if (card.column === card.saved) card.position = card.column.positionOf(card);
    place(card, column, 0);
    focusOn(card);
    if (!card.isSaving) {
      const done = save(card).finally(() => saves.delete(card.taskId));
      saves.set(card.taskId, done);
    }
  };
}
