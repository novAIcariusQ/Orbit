// Points and boxes. A box is { x, y, width, height } with the centre at x, y.

import { ARROW_SCALE } from './look.js';

// The arrow sizes of Cytoscape (getArrowWidth), so that the SVG file matches the canvas.
const arrowSize = (lineWidth) => Math.max((13.37 * lineWidth) ** 0.9, 29) * ARROW_SCALE;

// A point `back` behind the tip and `side` away from the axis of an arrow.
function behind(tip, from, back, side = 0) {
  const length = Math.hypot(tip.x - from.x, tip.y - from.y) || 1;
  const x = (tip.x - from.x) / length;
  const y = (tip.y - from.y) / length;
  return { x: tip.x - x * back - y * side, y: tip.y - y * back + x * side };
}

export function triangle(tip, from, lineWidth) {
  const size = arrowSize(lineWidth);
  return [tip, behind(tip, from, 0.3 * size, 0.15 * size), behind(tip, from, 0.3 * size, -0.15 * size)];
}

export const dotRadius = (lineWidth) => 0.15 * arrowSize(lineWidth);

// The line ends inside the arrow: a square end would stick out at the tip.
export const lineEnd = (tip, from, lineWidth) => behind(tip, from, 0.2 * arrowSize(lineWidth));

// A point of a quadratic curve, or of a straight line when there is no control point.
export function pointAt({ source, control, target }, part) {
  const middle = control ?? { x: (source.x + target.x) / 2, y: (source.y + target.y) / 2 };
  const mix = (axis) =>
    (1 - part) ** 2 * source[axis] + 2 * part * (1 - part) * middle[axis] + part ** 2 * target[axis];
  return { x: mix('x'), y: mix('y') };
}

export function boundsOf(boxes, margin) {
  const left = Math.min(...boxes.map((box) => box.x - box.width / 2)) - margin;
  const top = Math.min(...boxes.map((box) => box.y - box.height / 2)) - margin;
  const right = Math.max(...boxes.map((box) => box.x + box.width / 2)) + margin;
  const bottom = Math.max(...boxes.map((box) => box.y + box.height / 2)) + margin;
  return { left, top, width: right - left, height: bottom - top };
}

export const isInside = (point, box) =>
  Math.abs(point.x - box.x) <= box.width / 2 && Math.abs(point.y - box.y) <= box.height / 2;

const overlaps = (one, other, gap) =>
  Math.abs(one.x - other.x) < (one.width + other.width) / 2 + gap
  && Math.abs(one.y - other.y) < (one.height + other.height) / 2 + gap;

const GAP = 24;

// The nearest place for a new node around `box` that covers no other node.
export function freePlace(box, others) {
  const step = { x: box.width + GAP, y: box.height + GAP };
  for (let ring = 0; ; ring += 1) {
    const around = [];
    for (let column = -ring; column <= ring; column += 1) {
      for (let row = -ring; row <= ring; row += 1) {
        if (Math.max(Math.abs(column), Math.abs(row)) !== ring) continue;
        around.push({ ...box, x: box.x + column * step.x, y: box.y + row * step.y });
      }
    }
    const free = around
      .filter((place) => !others.some((other) => overlaps(place, other, GAP / 2)))
      .sort((one, other) => Math.hypot(one.x - box.x, one.y - box.y) - Math.hypot(other.x - box.x, other.y - box.y));
    if (free.length) return { x: Math.round(free[0].x), y: Math.round(free[0].y) };
  }
}
