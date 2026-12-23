// The handle on the edge of a node: drag it to another node to connect the two. It sits
// on the node under the mouse, or on the selected one. "Connect to" in the panel does
// the same without dragging.

import { h, svg } from '../../lib/dom.js';
import { tr } from '../../lib/i18n.js';
import { isInside } from './geometry.js';

export function createConnector({ cy, stage, onConnect }) {
  let isEnabled = false;
  let from = null;
  let target = null;

  const line = svg('line', null);
  const draft = svg('svg', { class: 'graph-draft', 'aria-hidden': 'true' }, line);
  const handle = h('div', { class: 'graph-handle', title: tr('graph.handle'), 'aria-hidden': 'true', hidden: true }, '+');
  draft.style.display = 'none';

  const startOf = (node) => {
    const { x, y } = node.renderedPosition();
    return { x: x + node.renderedOuterWidth() / 2, y };
  };

  function placeHandle() {
    const isVisible = Boolean(isEnabled && from?.inside() && from.visible());
    handle.hidden = !isVisible;
    if (!isVisible) return;
    const { x, y } = startOf(from);
    handle.style.left = `${x}px`;
    handle.style.top = `${y}px`;
  }

  function attach(id) {
    from = id ? cy.nodes().filter((node) => node.id() === id)[0] ?? null : null;
    placeHandle();
  }

  function setTarget(next) {
    if (next === target) return;
    target?.removeClass('is-target');
    next?.addClass('is-target');
    target = next;
  }

  function follow(event) {
    const { left, top } = stage.getBoundingClientRect();
    const pointer = { x: event.clientX - left, y: event.clientY - top };
    const start = startOf(from);
    for (const [name, value] of Object.entries({ x1: start.x, y1: start.y, x2: pointer.x, y2: pointer.y })) {
      line.setAttribute(name, value);
    }
    const point = { x: (pointer.x - cy.pan('x')) / cy.zoom(), y: (pointer.y - cy.pan('y')) / cy.zoom() };
    const under = cy.nodes(':visible').filter((node) => node !== from
      && isInside(point, { ...node.position(), width: node.outerWidth(), height: node.outerHeight() }));
    setTarget(under[0] ?? null);
  }

  handle.addEventListener('pointerdown', (event) => {
    if (event.button !== 0) return;
    event.preventDefault();
    const drag = new AbortController();
    const listen = (element, name, action) => element.addEventListener(name, action, { signal: drag.signal });
    const stop = () => {
      drag.abort();
      setTarget(null);
      draft.style.display = 'none';
    };
    handle.setPointerCapture(event.pointerId);
    draft.style.display = '';
    follow(event);
    listen(handle, 'pointermove', follow);
    listen(handle, 'pointercancel', stop);
    // Before anybody else: Esc also closes the panel.
    document.addEventListener('keydown', (keyEvent) => {
      if (keyEvent.key !== 'Escape') return;
      keyEvent.stopPropagation();
      stop();
    }, { capture: true, signal: drag.signal });
    listen(handle, 'pointerup', () => {
      const found = target;
      stop();
      if (found) onConnect(from.id(), found.id());
    });
  });

  cy.on('mouseover', 'node', ({ target: node }) => {
    if (isEnabled) attach(node.id());
  });
  cy.on('viewport resize', placeHandle);
  cy.on('position remove style', 'node', placeHandle);

  return {
    element: [draft, handle],
    attach,
    setEnabled(value) {
      isEnabled = value;
      placeHandle();
    },
  };
}
