// Controls of the task card that save themselves, without a button.

import { errorText } from '../../lib/api.js';
import { debounce, h } from '../../lib/dom.js';
import { t, tr } from '../../lib/i18n.js';
import { toast } from '../../ui/toast.js';

const STEP_PAUSE = 600;

export const showFailure = (error) => toast(errorText(error), { isError: true });

export function fillSelect(control, empty, options) {
  const { value } = control;
  control.replaceChildren(
    h('option', { value: '' }, tr(empty)), ...options.map(({ id, name }) => h('option', { value: id }, name)));
  control.value = value;
}

export const hasOption = (control, id) => [...control.options].some(({ value }) => value === id);

// Arrow keys change a select, a date or a number step by step, with an event for every
// step, so the control saves where the user stops or when they leave it.
//
// `saved()` is the value in `card.task`; `save(value, seen)` resolves with an outcome of
// conflict.js. Returns what to call after every update of the card.
export function saveItself(card, control, { name, saved, save }) {
  const saveLater = debounce(commit, STEP_PAUSE);
  const isTyped = control.tagName === 'INPUT';
  let known;
  let seen; // the task whose value the user began to change
  let isSaving = false;
  let refused; // the typed value that could not be saved

  function sync() {
    if (isSaving) return;
    const isUntouched = known === undefined || control.value === known;
    known = saved();
    if (!isUntouched && control.value !== known) return;
    control.value = known;
    // A select has no such value when the option was deleted in GitHub.
    known = control.value;
    seen = card.task;
  }

  async function commit() {
    const { value } = control;
    if (isSaving || value === known || !control.validity.valid) return;
    refused = undefined;
    known = value;
    isSaving = true;
    control.setAttribute('aria-busy', 'true');
    try {
      const outcome = await save(value, seen);
      if (outcome === 'saved') toast(t('task.saved', { field: name() }));
      if (outcome !== 'undecided') seen = card.task;
      // The version from GitHub was preferred to anything chosen here meanwhile.
      if (outcome === 'dropped') control.value = known;
    } catch (error) {
      showFailure(error);
      refused = isTyped ? value : undefined;
    }
    isSaving = false;
    control.removeAttribute('aria-busy');
    if (refused !== undefined && control.value === refused) {
      // What was typed stays, and leaving the field once more tries again.
      known = saved();
      return;
    }
    sync();
    // The user may have gone on while the request was on its way.
    saveLater();
  }

  function leave() {
    const { badInput, rangeUnderflow } = control.validity;
    if (!badInput && !rangeUnderflow) {
      commit();
      return;
    }
    control.value = known;
    sync();
    toast(t('task.not_saved', { field: name() }), { isError: true });
  }

  control.addEventListener('change', () => { if (control.value !== refused) saveLater(); });
  control.addEventListener('blur', leave);
  sync();
  return sync;
}
