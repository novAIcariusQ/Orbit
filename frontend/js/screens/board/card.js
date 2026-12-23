// A task on the board.

import { h } from '../../lib/dom.js';
import { t, tr } from '../../lib/i18n.js';
import { menuButton } from '../../ui/menu.js';
import { avatar } from '../../ui/people.js';
import { labelBadges, stateBadge } from '../backlog/task-list.js';

// `column` is where the card stands, `saved` what the server knows, `position` its
// place in the saved column.
export function createCard(task, column, menuItems) {
  const menu = menuButton({
    label: () => t('board.change_status', { title: task.title }),
    text: '\u22ef',
    className: 'icon-button',
    items: menuItems,
  });
  const element = h('li', { class: 'board-card', draggable: 'true', dataset: { item: task.item_id } },
    h('div', { class: 'board-card-head' },
      h('span', { class: 'muted' }, task.repository ? `${task.repository.name} #${task.number}` : tr('board.draft')),
      menu),
    // A link would otherwise be dragged on its own.
    h('a', { href: `/backlog/tasks/${task.id}`, draggable: 'false' }, task.title),
    h('div', { class: 'chips' }, task.state === 'closed' && stateBadge(task), labelBadges(task)),
    task.assignees.length > 0 && h('ul', { class: 'board-card-people' },
      task.assignees.map((person) => h('li', null, avatar(person), h('span', null, person.name)))));
  return { id: task.item_id, taskId: task.id, title: task.title, element, menu, column, saved: column, position: 0 };
}
