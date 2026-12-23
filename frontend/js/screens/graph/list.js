// The graph as text. A canvas says nothing to a screen reader, so this shows the same
// nodes and relations, with the same filters and the same panel.

import { h } from '../../lib/dom.js';
import { tr } from '../../lib/i18n.js';
import { emptyState } from '../../ui/states.js';
import { nameOf } from './model.js';
import { nodeButton, sentence } from './sentence.js';

export function createList({ onSelect }) {
  const element = h('div', { class: 'graph-list' });

  const headOf = ({ department: { head } }) =>
    head && h('span', { class: 'muted' }, ' ', tr('graph.head_is', { name: head.name }));

  // A visible department inside a hidden one starts a list of its own.
  function departmentList(model, nodeIds) {
    const branch = (nodes) => nodes.length > 0 && h('ul', { class: 'graph-tree' }, nodes.map((node) =>
      h('li', null, nodeButton(node, onSelect), headOf(node),
        branch(model.childrenOf(node).filter(({ id }) => nodeIds.has(id))))));
    const all = [...model.departments.values()].filter(({ id }) => nodeIds.has(id));
    return branch(all.filter((node) => !nodeIds.has(model.parentOf(node)?.id)));
  }

  function setCurrent(id) {
    for (const button of element.querySelectorAll('[data-node]')) {
      if (button.dataset.node === id) button.setAttribute('aria-current', 'true');
      else button.removeAttribute('aria-current');
    }
  }

  function draw(model, { nodeIds, edgeIds }) {
    const people = [...model.people.values()].filter(({ id }) => nodeIds.has(id))
      .sort((one, other) => nameOf(one).localeCompare(nameOf(other)));
    const relations = model.edges.filter(({ id }) => edgeIds.has(id));
    const part = (title, content) => content && h('section', null, h('h2', null, title), content);
    element.replaceChildren(...[
      part(tr('graph.departments'), departmentList(model, nodeIds)),
      part(tr('graph.people'), people.length > 0
        && h('ul', { class: 'graph-links' }, people.map((node) => h('li', null, nodeButton(node, onSelect))))),
      part(tr('graph.relations'), relations.length > 0
        && h('ul', { class: 'graph-relations' }, relations.map((edge) => h('li', null, sentence(model, edge, { onSelect }))))),
    ].filter(Boolean));
    if (!element.childElementCount) element.append(emptyState(tr('graph.nothing_title'), tr('graph.nothing_text')));
  }

  return {
    element,
    draw,
    setCurrent,
    focus: (id) => element.querySelector(`[data-node="${id}"]`)?.focus(),
  };
}
