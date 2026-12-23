import { setLeaveGuard } from '../../lib/router.js';
import { confirmLeaving } from '../../ui/dialog.js';

const isTyped = (control) => control.matches('textarea, input:not([type="radio"])') && control.value.trim() !== '';

// Ask before leaving while the form holds typed text. Call the returned function
// once the text is saved.
export function protectText(form) {
  let release = null;
  const stop = () => {
    release?.();
    release = null;
  };
  form.addEventListener('input', () => {
    stop();
    if ([...form.elements].some(isTyped)) release = setLeaveGuard(confirmLeaving);
  });
  return stop;
}
