// Puts a popover next to the control it belongs to: below, or above when only that
// side has room for it. Where neither has, the popover is cut to the larger side and
// scrolls: it must never cover the control.

const GAP = 4;

export function placeNear(popover, control) {
  popover.style.maxHeight = '';
  const anchor = control.getBoundingClientRect();
  const box = popover.getBoundingClientRect();
  // The visual viewport is what the keyboard of a phone leaves of the window.
  const { offsetTop, height: visibleHeight } = visualViewport;
  const above = anchor.top - offsetTop - 2 * GAP;
  const below = offsetTop + visibleHeight - anchor.bottom - 2 * GAP;
  const isBelow = box.height <= below || below >= above;
  const height = Math.min(box.height, isBelow ? below : above);
  const left = Math.min(anchor.left, innerWidth - box.width - GAP);
  popover.style.maxHeight = `${height}px`;
  popover.style.left = `${Math.max(GAP, left)}px`;
  popover.style.top = `${isBelow ? anchor.bottom + GAP : anchor.top - GAP - height}px`;
}
