// The look of the canvas in the terms of Cytoscape.

import {
  ARROW_SCALE, CORNER, EDGE_LABEL, FONT, FRAME, GREY, INK, LINE_HEIGHT, LINES, NODES, PAPER,
} from './look.js';

const HALO = '#999999';

const nodeStyle = (kind) => {
  const { fontSize, fontWeight, fill, color } = NODES[kind];
  return {
    selector: `node[kind = "${kind}"]`,
    style: { 'background-color': fill, color, 'font-size': fontSize, 'font-weight': fontWeight },
  };
};

const lineStyle = (line) => {
  const { width, dash } = LINES[line];
  return {
    selector: `edge[line = "${line}"]`,
    style: { width, ...(dash && { 'line-style': 'dashed', 'line-dash-pattern': dash }) },
  };
};

export const stylesheet = [
  {
    selector: 'node',
    style: {
      shape: 'round-rectangle',
      'corner-radius': CORNER,
      width: 'data(width)',
      height: 'data(height)',
      'border-width': FRAME,
      'border-color': INK,
      label: 'data(label)',
      'text-wrap': 'wrap',
      'text-max-width': 'data(width)',
      'text-valign': 'center',
      'text-halign': 'center',
      'font-family': FONT,
      'line-height': LINE_HEIGHT,
      'z-index': 1,
    },
  },
  ...Object.keys(NODES).map(nodeStyle),
  {
    selector: 'edge',
    style: {
      'curve-style': 'bezier',
      // The label sits half this far from the middle: parallel relations keep apart.
      'control-point-step-size': 90,
      'line-color': INK,
      'arrow-scale': ARROW_SCALE,
      'target-arrow-color': INK,
      'source-arrow-color': GREY,
    },
  },
  {
    selector: 'edge[label]',
    style: {
      label: 'data(label)',
      'text-wrap': 'wrap',
      'text-max-width': EDGE_LABEL.maxWidth,
      'text-events': 'yes',
      'text-background-color': PAPER,
      'text-background-opacity': 1,
      'text-background-padding': EDGE_LABEL.padding,
      color: INK,
      'font-family': FONT,
      'font-size': EDGE_LABEL.fontSize,
      'line-height': LINE_HEIGHT,
    },
  },
  ...Object.keys(LINES).map(lineStyle),
  { selector: 'edge[?isDirected]', style: { 'target-arrow-shape': 'triangle' } },
  {
    selector: 'edge[line = "contains"]',
    style: { 'line-color': GREY, 'source-arrow-shape': 'circle', events: 'no' },
  },
  { selector: '.is-hidden', style: { display: 'none' } },
  { selector: 'node.is-current', style: { 'outline-width': 3, 'outline-color': INK, 'outline-offset': 4 } },
  {
    selector: 'node.is-target',
    style: { 'outline-width': 3, 'outline-color': INK, 'outline-offset': 4, 'outline-style': 'dashed' },
  },
  {
    selector: 'edge.is-current',
    style: { 'underlay-color': HALO, 'underlay-opacity': 0.45, 'underlay-padding': 7 },
  },
];
