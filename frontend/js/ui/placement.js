// Puts a popover next to the control it belongs to: below, or above when there is no room.

const GAP = 4;

export function placeNear(popover, control) {
  const anchor = control.getBoundingClientRect();
  const box = popover.getBoundingClientRect();
  const left = Math.min(anchor.left, innerWidth - box.width - GAP);
  const fitsBelow = anchor.bottom + GAP + box.height <= innerHeight;
  const top = fitsBelow ? anchor.bottom + GAP : anchor.top - GAP - box.height;
  popover.style.left = `${Math.max(GAP, left)}px`;
  popover.style.top = `${Math.max(GAP, top)}px`;
}
