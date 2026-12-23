// The only module that knows Cytoscape. Everything else speaks in ids, positions and
// the model.

import cytoscape from '../../../vendor/cytoscape.js';
import { h, svg } from '../../lib/dom.js';
import { tr } from '../../lib/i18n.js';
import { createConnector } from './connector.js';
import { elementsOf } from './elements.js';
import { stylesheet } from './stylesheet.js';
import { typeName } from './type-name.js';

const MARGIN = 32;
const LEAST_OPEN_HEIGHT = 200;
const CLOSEST_FIT = 1.2;
const ZOOM_STEP = 1.3;
const PAN_STEP = 60;
const MOVE_STEP = 20;
const ARROWS = { ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] };
// Browsers refuse a larger canvas and give back an empty picture.
const LARGEST_SIDE = 12000;

// Without a box of its own a layout would depend on the size of the window.
const LAYOUTS = {
  hierarchy: ({ roots }) => ({
    name: 'breadthfirst', roots, spacingFactor: 1.15, boundingBox: { x1: 0, y1: 0, w: 1, h: 1 },
  }),
  force: ({ count }) => ({
    name: 'cose', randomize: false, componentSpacing: 120, nodeOverlap: 40, gravity: 0.4,
    boundingBox: { x1: 0, y1: 0, w: 360 * Math.sqrt(count), h: 270 * Math.sqrt(count) },
    nodeRepulsion: () => 400000, idealEdgeLength: () => 150, edgeElasticity: () => 100,
  }),
};

const pen = document.createElement('canvas').getContext('2d');
function measure(text, font) {
  pen.font = font;
  return pen.measureText(text).width;
}

const zoomButton = (label, icon, onclick) =>
  h('button', { type: 'button', class: 'button graph-zoom', 'aria-label': label, title: label, onclick },
    svg('svg', { viewBox: '0 0 16 16', 'aria-hidden': 'true' }, svg('path', { d: icon })));

const boxOf = (node) => ({ ...node.position(), width: node.width(), height: node.height() });

// onSelect(id or null), onMove([{ id, x, y }]), onConnect(fromId, toId)
const FARTHEST = 0.1; // the least zoom, unless the whole graph needs less

export function createCanvas({ onSelect, onMove, onConnect }) {
  const stage = h('div', { class: 'graph-stage' });
  const cy = cytoscape({
    // The default layout fails in a container that is not on the page yet.
    container: stage, style: stylesheet, layout: { name: 'preset' }, minZoom: FARTHEST, maxZoom: 3,
    boxSelectionEnabled: false, autounselectify: true, autoungrabify: true,
  });
  const connector = createConnector({ cy, stage, onConnect });
  let model = null;
  let size = { width: 0, height: 0 };
  let isEditing = false;
  let currentId = null;
  let isFitDue = true;

  const middle = () => ({ x: size.width / 2, y: size.height / 2 });
  const shown = () => cy.elements(':visible');

  function fit() {
    // Behind the list the canvas has no size: catch up when it is back.
    isFitDue = !stage.clientWidth;
    if (isFitDue || !shown().length) return;
    const box = shown().boundingBox();
    cy.minZoom(Math.min(FARTHEST, (size.width - 2 * MARGIN) / box.w, (size.height - 2 * MARGIN) / box.h));
    cy.fit(shown(), MARGIN);
    if (cy.zoom() > CLOSEST_FIT) {
      cy.zoom(CLOSEST_FIT);
      cy.center(shown());
    }
  }

  const zoomBy = (factor) => cy.zoom({ level: cy.zoom() * factor, renderedPosition: middle() });

  const positionsOf = (nodes) => nodes.map((node) => {
    const { x, y } = node.position();
    return { id: node.id(), x: Math.round(x), y: Math.round(y) };
  });

  // The part of the canvas that is on the screen and not under the panel of a phone.
  function openArea(cover) {
    const box = stage.getBoundingClientRect();
    const bottom = Math.min(box.bottom, innerHeight, cover?.getBoundingClientRect().top ?? Infinity);
    const top = Math.max(box.top, 0);
    return { top: top - box.top, bottom: bottom - box.top };
  }

  // The sheet of a phone may cover the whole canvas: bring its upper part back.
  function scrollIntoSight(cover) {
    const { top, bottom } = openArea(cover);
    if (bottom - top < LEAST_OPEN_HEIGHT) frame.scrollIntoView({ block: 'start' });
  }

  function centre(id, cover) {
    const element = cy.getElementById(id);
    if (!element.length || !size.width) return;
    const { top, bottom } = openArea(cover);
    const box = element.renderedBoundingBox({ includeOverlays: false });
    const y = bottom - top > MARGIN * 2 ? (top + bottom) / 2 : size.height / 2;
    cy.panBy({ x: size.width / 2 - (box.x1 + box.x2) / 2, y: y - (box.y1 + box.y2) / 2 });
  }

  // Leaves the view alone while the element is in sight.
  function reveal(id, cover) {
    const element = cy.getElementById(id);
    if (!element.length) return;
    const { top, bottom } = openArea(cover);
    const box = element.renderedBoundingBox({ includeOverlays: false });
    const isInSight = box.x1 >= 0 && box.x2 <= size.width && box.y1 >= top && box.y2 <= bottom;
    if (!isInSight) centre(id, cover);
  }

  const frame = h('div', {
    class: 'graph-canvas', tabindex: '0', role: 'application',
    'aria-label': tr('graph.canvas'), 'aria-describedby': 'graph-keys',
  },
    stage, connector.element,
    h('p', { id: 'graph-keys', class: 'visually-hidden' }, tr('graph.keys')),
    h('div', { class: 'graph-zooms' },
      zoomButton(tr('graph.zoom_in'), 'M8 2v12M2 8h12', () => zoomBy(ZOOM_STEP)),
      zoomButton(tr('graph.zoom_out'), 'M2 8h12', () => zoomBy(1 / ZOOM_STEP)),
      zoomButton(tr('graph.fit'), 'M2 6V2h4M10 2h4v4M14 10v4h-4M6 14H2v-4', fit)));

  function moveCurrent([x, y]) {
    const node = cy.nodes(':visible').filter((candidate) => candidate.id() === currentId);
    if (!isEditing || !node.length) return false;
    node.position({ x: node.position('x') + x * MOVE_STEP, y: node.position('y') + y * MOVE_STEP });
    reveal(currentId);
    onMove(positionsOf(node));
    return true;
  }

  frame.addEventListener('keydown', (event) => {
    if (event.target !== frame || event.ctrlKey || event.metaKey || event.altKey) return;
    const arrow = ARROWS[event.key];
    if (arrow) {
      if (!moveCurrent(arrow)) cy.panBy({ x: -arrow[0] * PAN_STEP, y: -arrow[1] * PAN_STEP });
    } else if (event.key === '+' || event.key === '=') zoomBy(ZOOM_STEP);
    else if (event.key === '-') zoomBy(1 / ZOOM_STEP);
    else if (event.key === '0') fit();
    else return;
    event.preventDefault();
  });

  cy.on('tap', ({ target }) => onSelect(target === cy ? null : target.id()));
  cy.on('dragfree', 'node', ({ target }) => onMove(positionsOf(target)));
  cy.on('mouseover', 'node, edge', () => stage.classList.add('is-over'));
  cy.on('mouseout', 'node, edge', () => stage.classList.remove('is-over'));

  function resize() {
    const { clientWidth: width, clientHeight: height } = stage;
    if (!width) return;
    size = { width, height };
    cy.resize();
    if (isFitDue) {
      fit();
      if (currentId) centre(currentId);
    }
  }
  // Cytoscape remembers where the canvas stands on the page and notices neither a bar that
  // appears above it nor a banner that goes away: the wrong node would be grabbed.
  for (const name of ['pointerenter', 'pointerdown']) {
    stage.addEventListener(name, () => cy.resize(), { capture: true });
  }
  const observer = new ResizeObserver(resize);
  observer.observe(stage);

  // While nobody can move the nodes, a drag that starts on one moves the view.
  function letNodesPan() {
    if (isEditing) cy.nodes().unpanify();
    else cy.nodes().panify();
  }

  function setCurrent(id) {
    currentId = id;
    cy.elements('.is-current').removeClass('is-current');
    if (id) cy.getElementById(id).addClass('is-current');
    connector.attach(isEditing ? id : null);
  }

  function setVisible({ nodeIds, edgeIds }) {
    cy.batch(() => {
      cy.nodes().forEach((node) => { node.toggleClass('is-hidden', !nodeIds.has(node.id())); });
      cy.edges('[label]').forEach((edge) => { edge.toggleClass('is-hidden', !edgeIds.has(edge.id())); });
    });
  }

  function arrange(name) {
    const hidden = cy.elements('.is-hidden');
    hidden.removeClass('is-hidden');
    const roots = cy.nodes().filter((node) => {
      const { department } = model.nodesById.get(node.id());
      return department && !model.parentOf(model.nodesById.get(node.id()));
    });
    cy.layout({ ...LAYOUTS[name]({ roots, count: cy.nodes().length }), animate: false, fit: false }).run();
    hidden.addClass('is-hidden');
    fit();
    return positionsOf(cy.nodes());
  }

  // The marks of the editor do not belong into a picture.
  function withoutMarks(draw) {
    const current = currentId;
    setCurrent(null);
    try {
      return draw();
    } finally {
      setCurrent(current);
    }
  }

  function toPng() {
    const box = shown().boundingBox();
    const scale = Math.min(2, LARGEST_SIDE / Math.max(box.w, box.h));
    return withoutMarks(() => cy.png({ output: 'blob-promise', full: true, scale, bg: '#ffffff' }));
  }

  const describeEdge = (edge) => ({
    ...edge.data(),
    source: edge.sourceEndpoint(),
    target: edge.targetEndpoint(),
    control: edge.controlPoints()?.[0],
    middle: edge.midpoint(),
  });

  return {
    element: frame,
    fit,
    resize,
    centre,
    scrollIntoSight,
    reveal,
    setVisible,
    setCurrent,
    arrange,
    toPng,
    setModel(next) {
      model = next;
      cy.json({ elements: elementsOf(model, { typeName, measure }) });
      letNodesPan();
    },
    setEditing(value) {
      isEditing = value;
      cy.autoungrabify(!value);
      letNodesPan();
      stage.classList.toggle('is-editing', value);
      connector.attach(value ? currentId : null);
      connector.setEnabled(value);
    },
    place(positions) {
      cy.batch(() => {
        for (const { id, x, y } of positions) cy.getElementById(id).position({ x, y });
      });
      fit();
    },
    positions: () => positionsOf(cy.nodes()),
    boxes: () => cy.nodes(':visible').map(boxOf),
    centreOfView: () => ({
      x: (middle().x - cy.pan('x')) / cy.zoom(), y: (middle().y - cy.pan('y')) / cy.zoom(),
    }),
    describe: () => ({
      nodes: cy.nodes(':visible').map((node) => ({ ...node.data(), ...node.position() })),
      // The ends of a line between two nodes that lie on each other are nowhere.
      edges: cy.edges(':visible').map(describeEdge)
        .filter(({ source, target }) => Number.isFinite(source?.x) && Number.isFinite(target?.x)),
    }),
    destroy() {
      observer.disconnect();
      cy.destroy();
    },
  };
}
