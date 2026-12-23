// Dragging cards to another column: with a mouse, or on a tablet after a long press.
// Phones change the status through the menu of the card.

const wideScreen = matchMedia('(width >= 768px)');
const EDGE = 100; // px from the side where the board begins to scroll
const TOP_SPEED = 1.2; // px per millisecond

// From -1 at the left side of the board to 1 at the right one, 0 in between.
function pull(board, x) {
  const { left, right } = board.getBoundingClientRect();
  if (x < left + EDGE) return Math.max(-1, (x - left - EDGE) / EDGE);
  if (x > right - EDGE) return Math.min(1, (x - right + EDGE) / EDGE);
  return 0;
}

export function enableDragging(board, { cardOf, columnOf, onDrop }) {
  let card = null;
  let target = null;
  let pointerX = null;

  function setTarget(column) {
    target?.element.classList.remove('is-target');
    target = column;
    target?.element.classList.add('is-target');
  }

  function scrollAtEdges(previous) {
    requestAnimationFrame((time) => {
      if (!card) return;
      if (pointerX !== null) board.scrollLeft += pull(board, pointerX) * TOP_SPEED * (time - previous);
      scrollAtEdges(time);
    });
  }

  function finish() {
    card?.element.classList.remove('is-dragged');
    card = null;
    pointerX = null;
    setTarget(null);
  }

  board.addEventListener('dragstart', (event) => {
    if (!wideScreen.matches) {
      event.preventDefault();
      return;
    }
    const element = event.target.closest?.('.board-card');
    if (!element) return;
    card = cardOf(element);
    event.dataTransfer.effectAllowed = 'move';
    event.dataTransfer.setData('text/plain', card.title);
    // Later, because the browser is about to take the picture that follows the pointer.
    requestAnimationFrame(() => card?.element.classList.add('is-dragged'));
    scrollAtEdges(performance.now());
  });

  board.addEventListener('dragover', (event) => {
    if (!card) return;
    pointerX = event.clientX;
    const column = columnOf(event.target);
    setTarget(column === card.column ? null : column);
    if (target) event.preventDefault();
  });

  board.addEventListener('dragleave', (event) => {
    if (board.contains(event.relatedTarget)) return;
    pointerX = null;
    setTarget(null);
  });

  board.addEventListener('drop', (event) => {
    if (!target) return;
    event.preventDefault();
    const [moved, column] = [card, target];
    finish();
    onDrop(moved, column);
  });

  board.addEventListener('dragend', finish);
}
