// A relation as a sentence: "Ana Souza manages Engineering". The names lead to the nodes.

import { h } from '../../lib/dom.js';
import { nameOf } from './model.js';
import { typeName } from './type-name.js';

export const nodeButton = (node, onSelect) =>
  h('button', { type: 'button', class: 'graph-link', 'data-node': node.id, onclick: () => onSelect(node.id) }, nameOf(node));

export function readSentence(model, edge) {
  const from = nameOf(model.nodesById.get(edge.from_node_id));
  const to = nameOf(model.nodesById.get(edge.to_node_id));
  return `${from} ${typeName(model.typesById.get(edge.type_id))} ${to}`;
}

// `seenFrom` is the node whose panel shows the sentence: its own name is no link.
export function sentence(model, edge, { onSelect, seenFrom }) {
  const type = model.typesById.get(edge.type_id);
  const ends = [model.nodesById.get(edge.from_node_id), model.nodesById.get(edge.to_node_id)];
  if (!type.directed && ends[1] === seenFrom) ends.reverse();
  const [first, second] = ends.map((node) => (node === seenFrom ? nameOf(node) : nodeButton(node, onSelect)));
  return [
    h('p', null, first, ' ', () => typeName(type), ' ', second),
    edge.description && h('p', { class: 'muted' }, edge.description),
  ];
}
