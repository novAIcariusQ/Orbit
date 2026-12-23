// What is known about the selected node or relation. A column next to the graph, below
// 1024px a sheet at the bottom of the screen.

import { h } from '../../lib/dom.js';
import { tr } from '../../lib/i18n.js';
import { avatar } from '../../ui/people.js';
import { nameOf } from './model.js';
import { nodeButton, sentence } from './sentence.js';
import { typeName } from './type-name.js';

const section = (title, ...content) => h('section', null, h('h3', null, title), ...content);
const linkList = (nodes, onSelect) =>
  h('ul', { class: 'graph-links' }, nodes.map((node) => h('li', null, nodeButton(node, onSelect))));

const cardLink = (person) => h('a', { class: 'button', href: `/people/${person.id}` }, tr('graph.open_card'));

function headSection(model, head, onSelect) {
  const node = model.people.get(head.id);
  return section(tr('graph.head'),
    node ? linkList([node], onSelect) : h('p', null, head.name),
    h('a', { class: 'graph-card-link', href: `/people/${head.id}` }, tr('graph.open_card')));
}

function departmentFacts(model, node, onSelect) {
  const { description, head } = node.department;
  const parent = model.parentOf(node);
  const children = model.childrenOf(node);
  return [
    description && h('p', { class: 'graph-description' }, description),
    head && headSection(model, head, onSelect),
    parent && section(tr('graph.parent'), linkList([parent], onSelect)),
    children.length > 0 && section(tr('graph.children'), linkList(children, onSelect)),
  ];
}

function personFacts(model, node, onSelect) {
  const led = model.ledBy(node);
  return [
    led.length > 0 && section(tr('graph.leads'), linkList(led, onSelect)),
    h('div', null, cardLink(node.person)),
  ];
}

function relationsSection(model, node, { onSelect, editor }) {
  const relations = model.relationsOf(node);
  if (!relations.length) return section(tr('graph.relations'), h('p', { class: 'muted' }, tr('graph.no_relations')));
  return section(tr('graph.relations'), h('ul', { class: 'graph-relations' }, relations.map((edge) =>
    h('li', null,
      sentence(model, edge, { onSelect, seenFrom: node }),
      editor && editor.edgeActions(edge, node.id)))));
}

export function nodeDetails(model, node, { onSelect, editor }) {
  const facts = node.department ? departmentFacts : personFacts;
  return {
    kind: tr(`graph.kinds.${node.kind}`),
    name: nameOf(node),
    picture: node.person && avatar(node.person),
    content: [
      facts(model, node, onSelect),
      relationsSection(model, node, { onSelect, editor }),
      editor && editor.nodeActions(node),
    ],
  };
}

export function edgeDetails(model, edge, { onSelect, editor }) {
  const end = (id) => linkList([model.nodesById.get(id)], onSelect);
  return {
    kind: tr('graph.kinds.relation'),
    name: () => typeName(model.typesById.get(edge.type_id)),
    content: [
      edge.description && h('p', { class: 'graph-description' }, edge.description),
      section(tr('graph.from'), end(edge.from_node_id)),
      section(tr('graph.to'), end(edge.to_node_id)),
      editor && editor.edgeActions(edge),
    ],
  };
}

export function createPanel({ onClose }) {
  const element = h('aside', { class: 'graph-panel', 'aria-label': tr('graph.panel'), hidden: true });
  return {
    element,
    hide() {
      element.hidden = true;
      element.replaceChildren();
    },
    show({ kind, name, picture, content }) {
      element.replaceChildren(
        h('header', { class: 'graph-panel-header' },
          picture ?? '',
          h('div', null,
            h('p', { class: 'muted' }, kind),
            h('h2', { tabindex: '-1' }, name)),
          h('button', {
            type: 'button', class: 'icon-button', 'aria-label': tr('graph.close_panel'), onclick: onClose,
          }, '\u00d7')),
        h('div', { class: 'graph-panel-body' }, content));
      element.hidden = false;
      element.scrollTop = 0;
    },
    focus: () => element.querySelector('h2')?.focus({ preventScroll: true }),
  };
}
