// Turns the graph into elements for Cytoscape. Labels are broken into lines here and
// not by the library, so that the SVG file gets the same lines.

import { nameOf } from './model.js';
import { EDGE_LABEL, fontOf, LINE_HEIGHT, NODE_PADDING, NODES } from './look.js';

const ELLIPSIS = '\u2026';

function breakWord(word, fits) {
  const pieces = [''];
  for (const character of word) {
    if (pieces.at(-1) && !fits(pieces.at(-1) + character)) pieces.push('');
    pieces[pieces.length - 1] += character;
  }
  return pieces;
}

function shorten(line, fits) {
  let text = line;
  while (text && !fits(text + ELLIPSIS)) text = text.slice(0, -1);
  return text + ELLIPSIS;
}

// `fits(text)` tells whether a text has room on one line.
function wrapText(text, fits, maxLines) {
  const [first, ...words] = text.trim().split(/\s+/).flatMap((word) => breakWord(word, fits));
  const lines = [first];
  for (const word of words) {
    const longer = `${lines.at(-1)} ${word}`;
    if (fits(longer)) lines[lines.length - 1] = longer;
    else lines.push(word);
  }
  if (lines.length <= maxLines) return lines;
  return [...lines.slice(0, maxLines - 1), shorten(lines[maxLines - 1], fits)];
}

// `measure(text, font)` is the width of a text in pixels.
function nodeElement(node, measure) {
  const look = NODES[node.kind];
  const fits = (text) => measure(text, fontOf(look)) <= look.width - 2 * NODE_PADDING;
  const lines = wrapText(nameOf(node), fits, look.maxLines);
  return {
    group: 'nodes',
    data: {
      id: node.id,
      kind: node.kind,
      lines,
      label: lines.join('\n'),
      width: look.width,
      height: Math.max(look.height, lines.length * look.fontSize * LINE_HEIGHT + 2 * NODE_PADDING),
    },
    position: { x: node.x, y: node.y },
  };
}

function edgeElement(edge, type, typeName, measure) {
  const width = (text) => measure(text, fontOf(EDGE_LABEL));
  const lines = wrapText(typeName(type), (text) => width(text) <= EDGE_LABEL.maxWidth, EDGE_LABEL.maxLines);
  return {
    group: 'edges',
    data: {
      id: edge.id,
      source: edge.from_node_id,
      target: edge.to_node_id,
      line: type.line_style,
      isDirected: type.directed,
      lines,
      label: lines.join('\n'),
      labelWidth: Math.max(...lines.map(width)),
    },
  };
}

// Nesting is a line of its own kind and not a box around the children: every department
// keeps the place it was dragged to, and both automatic layouts can work with it.
const containsElement = (parent, child) => ({
  group: 'edges',
  data: { id: `contains-${child.id}`, source: parent.id, target: child.id, line: 'contains', isDirected: false },
});

export function elementsOf(model, { typeName, measure }) {
  const nested = [...model.departments.values()].filter(model.parentOf);
  return {
    nodes: model.nodes.map((node) => nodeElement(node, measure)),
    edges: [
      ...nested.map((node) => containsElement(model.parentOf(node), node)),
      ...model.edges.map((edge) => edgeElement(edge, model.typesById.get(edge.type_id), typeName, measure)),
    ],
  };
}
