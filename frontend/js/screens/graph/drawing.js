// The graph as a standalone SVG file, drawn from the geometry the canvas reports.

import { svg } from '../../lib/dom.js';
import { boundsOf, dotRadius, lineEnd, pointAt, triangle } from './geometry.js';
import { CORNER, EDGE_LABEL, FONT, FRAME, GREY, INK, LINE_HEIGHT, LINES, NODES, PAPER } from './look.js';

const MARGIN = 24;
// Half of what the capitals of Arial take above the baseline: centres a line of text.
const HALF_CAPITAL = 0.36;
// XML has no way to write these characters down, not even escaped.
const FORBIDDEN = /[\u0000-\u0008\u000b\u000c\u000e-\u001f\ufffe\uffff]/g;

const round = (value) => Math.round(value * 100) / 100;
const pair = ({ x, y }) => `${round(x)} ${round(y)}`;

function textLines({ x, y, lines, fontSize, fontWeight, fill }) {
  const step = fontSize * LINE_HEIGHT;
  const firstLine = y - ((lines.length - 1) / 2) * step + HALF_CAPITAL * fontSize;
  return svg('text', { 'font-size': fontSize, 'font-weight': fontWeight, 'text-anchor': 'middle', fill },
    lines.map((line, index) =>
      svg('tspan', { x: round(x), y: round(firstLine + index * step) }, line.replace(FORBIDDEN, ''))));
}

function drawNode({ kind, x, y, width, height, lines }) {
  const look = NODES[kind];
  return svg('g', null,
    svg('rect', {
      x: round(x - width / 2), y: round(y - height / 2), width, height, rx: CORNER,
      fill: look.fill, stroke: INK, 'stroke-width': FRAME,
    }),
    textLines({ x, y, lines, fontSize: look.fontSize, fontWeight: look.fontWeight, fill: look.color }));
}

function drawLine({ line, isDirected, source, control, target }) {
  const { width, dash } = LINES[line];
  const isNesting = line === 'contains';
  const color = isNesting ? GREY : INK;
  const beforeTarget = pointAt({ source, control, target }, 0.9);
  const end = isDirected ? lineEnd(target, beforeTarget, width) : target;
  return svg('g', null,
    svg('path', {
      d: `M${pair(source)}${control ? `Q${pair(control)} ` : 'L'}${pair(end)}`,
      fill: 'none', stroke: color, 'stroke-width': width, 'stroke-dasharray': dash?.join(' '),
    }),
    isNesting && svg('circle', { cx: round(source.x), cy: round(source.y), r: round(dotRadius(width)), fill: color }),
    isDirected && svg('path', { d: `M${triangle(target, beforeTarget, width).map(pair).join('L')}Z`, fill: color }));
}

const labelBox = ({ middle, lines, labelWidth }) => ({
  x: middle.x,
  y: middle.y,
  width: labelWidth + 2 * EDGE_LABEL.padding,
  height: lines.length * EDGE_LABEL.fontSize * LINE_HEIGHT + 2 * EDGE_LABEL.padding,
});

function drawLabel(edge) {
  const { x, y, width, height } = labelBox(edge);
  return svg('g', null,
    svg('rect', { x: round(x - width / 2), y: round(y - height / 2), width: round(width), height, fill: PAPER }),
    textLines({ x, y, lines: edge.lines, fontSize: EDGE_LABEL.fontSize, fontWeight: EDGE_LABEL.fontWeight, fill: INK }));
}

// `title` names the picture for screen readers and image viewers.
export function drawGraph({ nodes, edges }, title) {
  const labelled = edges.filter((edge) => edge.lines);
  const bends = edges.map((edge) => ({ ...pointAt(edge, 0.5), width: 0, height: 0 }));
  const { left, top, width, height } = boundsOf([...nodes, ...bends, ...labelled.map(labelBox)], MARGIN);
  return svg('svg', {
    viewBox: [left, top, width, height].map(round).join(' '),
    width: round(width), height: round(height), 'font-family': FONT,
  },
    svg('title', null, title.replace(FORBIDDEN, '')),
    svg('rect', { x: round(left), y: round(top), width: round(width), height: round(height), fill: PAPER }),
    edges.map(drawLine), labelled.map(drawLabel), nodes.map(drawNode));
}

export const toSvgFile = (picture) =>
  new Blob(['<?xml version="1.0" encoding="UTF-8"?>\n', new XMLSerializer().serializeToString(picture)],
    { type: 'image/svg+xml' });
