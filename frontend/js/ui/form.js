// Labelled fields and forms that put server errors next to the right input.
//
//   const form = buildForm({
//     fields: [
//       textField({ name: 'name', label: tr('people.name'), required: true, maxlength: 120 }),
//       textArea({ name: 'notes', label: tr('people.notes') }),
//     ],
//     submit: tr('common.save'),
//     onSubmit: async (values) => { ... },   // throw ApiError to show it in the form
//   });

import { errorText } from '../lib/api.js';
import { hasCyrillic, removeCyrillic, splitCyrillic } from '../lib/cyrillic.js';
import { h, uniqueId } from '../lib/dom.js';
import { hasText, t, tr } from '../lib/i18n.js';
import { announce } from './announcer.js';

// The hint stands above the input: a phone keyboard would cover it below.
// `body` is what goes into the page when the control sits inside something larger.
export function field({ label, hint, control, body = control, isOptional = false }) {
  const id = control.id || uniqueId('field');
  control.id = id;
  const hintId = `${id}-hint`;
  if (hint) {
    control.dataset.hint = hintId;
    control.setAttribute('aria-describedby', hintId);
  }
  return h('div', { class: 'field' },
    h('label', { for: id }, label, isOptional && h('span', { class: 'optional' }, ' ', tr('common.optional'))),
    hint && h('p', { class: 'field-hint', id: hintId }, hint),
    body);
}

const labelled = (control, { label, hint, required }) =>
  field({ label, hint, control, body: markCyrillic(control), isOptional: !required });

export const textField = ({ label, hint, ...props }) =>
  labelled(h('input', { type: 'text', autocomplete: 'off', ...props }), { label, hint, ...props });

export const textArea = ({ label, hint, ...props }) =>
  labelled(h('textarea', { rows: 6, ...props }), { label, hint, ...props });

// options: [{ value, text }]; text may be live.
export const selectField = ({ label, hint, options, ...props }) =>
  labelled(
    h('select', props, options.map(({ value, text }) => h('option', { value }, text))),
    { label, hint, ...props },
  );

export const checkbox = ({ label, ...props }) =>
  h('label', { class: 'checkbox' }, h('input', { type: 'checkbox', ...props }), h('span', null, label));

// Cyrillic that came from GitHub is allowed to stay on screen but not to be saved.
// A layer behind the transparent input repeats its text and marks the characters.
function markCyrillic(control) {
  if (!hasCyrillic(control.value)) return control;
  const layer = h('div', { class: 'marks', 'aria-hidden': 'true' });
  const clean = h('button', { type: 'button', class: 'button button-small' }, tr('common.remove_cyrillic'));
  const note = h('div', { class: 'marks-note' }, h('p', null, tr('common.has_cyrillic')), clean);

  const redraw = () => {
    layer.replaceChildren(...splitCyrillic(control.value)
      .map((part, index) => (index % 2 ? h('mark', null, part) : part)), '\n');
    const isDirty = hasCyrillic(control.value);
    note.hidden = !isDirty;
    control.setCustomValidity(isDirty ? t('errors.cyrillic_not_allowed') : '');
    follow();
  };
  const follow = () => {
    layer.scrollTop = control.scrollTop;
    layer.scrollLeft = control.scrollLeft;
  };
  clean.addEventListener('click', () => {
    control.value = removeCyrillic(control.value);
    control.dispatchEvent(new Event('input', { bubbles: true }));
    control.focus();
  });
  control.addEventListener('input', redraw);
  control.addEventListener('scroll', follow);
  redraw();
  return h('div', { class: 'marked-field' }, h('div', { class: 'marks-frame' }, layer, control), note);
}

const problems = new WeakMap();

function describe(control) {
  const ids = [control.dataset.hint, problems.get(control)?.id].filter(Boolean);
  if (ids.length) control.setAttribute('aria-describedby', ids.join(' '));
  else control.removeAttribute('aria-describedby');
}

function clearProblem(control) {
  problems.get(control)?.remove();
  problems.delete(control);
  control.removeAttribute('aria-invalid');
  describe(control);
}

export function showProblem(control, text) {
  clearProblem(control);
  const problem = h('p', { class: 'field-problem', id: uniqueId('problem') }, text);
  (control.closest('.field, fieldset') ?? control.parentElement).append(problem);
  problems.set(control, problem);
  control.setAttribute('aria-invalid', 'true');
  describe(control);
}

function nativeProblem(control) {
  const { validity } = control;
  if (validity.valueMissing) return tr('errors.missing');
  if (validity.tooShort) return tr('errors.too_short', { count: control.minLength });
  if (validity.customError) return control.validationMessage;
  return tr(control.type === 'email' ? 'errors.email' : 'errors.invalid');
}

function checkControl(control) {
  if (control.validity.valid) clearProblem(control);
  else showProblem(control, nativeProblem(control));
  return control.validity.valid;
}

// A group of radio buttons is one control: its first button carries the problem.
function controlNamed(form, name) {
  const found = form.elements.namedItem(name);
  return found instanceof RadioNodeList ? found[0] : found;
}

const leaderOf = (control) => (control.type === 'radio' ? controlNamed(control.form, control.name) : control);

const controlsOf = (form) => [...form.elements].filter((control) =>
  control.willValidate && control.type !== 'submit' && leaderOf(control) === control);

// Empty optional inputs become null; checkboxes booleans.
export function readForm(form) {
  const values = {};
  for (const control of form.elements) {
    if (!control.name || control.disabled) continue;
    if (control.type === 'checkbox') values[control.name] = control.checked;
    else if (control.type === 'radio') { if (control.checked) values[control.name] = control.value; }
    else values[control.name] = control.type === 'password' ? control.value : control.value.trim() || null;
  }
  return values;
}

// A code without a text still tells which field to look at.
const problemText = (code) => tr(hasText(`errors.${code}`) ? `errors.${code}` : 'errors.invalid');

export function showFormError(form, error) {
  const byName = Object.entries(error.fields ?? {})
    .map(([name, code]) => [controlNamed(form, name), code])
    .filter(([control]) => control);
  for (const [control, code] of byName) showProblem(control, problemText(code));
  if (byName.length) byName[0][0].focus();
  form.querySelector(':scope > .form-error')?.remove();
  if (byName.length) return;
  const message = h('p', { class: 'form-error', tabindex: '-1' }, () => errorText(error));
  form.querySelector(':scope > .actions').before(message);
  message.focus();
}

export function buildForm({ fields, submit, onSubmit, extraActions = [], ...props }) {
  const button = h('button', { type: 'submit', class: 'button button-primary' }, submit);
  const others = [extraActions].flat().filter((action) => action instanceof HTMLButtonElement);
  const setDisabled = (isDisabled) => { for (const each of [button, ...others]) each.disabled = isDisabled; };
  const form = h('form', { class: 'form', novalidate: true, ...props },
    fields, h('div', { class: 'actions' }, extraActions, button));

  // Speak up when the user leaves a field, not while typing; take it back at once.
  form.addEventListener('change', ({ target }) => {
    const control = leaderOf(target);
    if (control.willValidate && !checkControl(control)) announce(problems.get(control).textContent);
  });
  form.addEventListener('input', ({ target }) => {
    const control = leaderOf(target);
    if (problems.has(control) && control.validity.valid) clearProblem(control);
  });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (button.disabled) return;
    form.querySelector(':scope > .form-error')?.remove();
    const wrong = controlsOf(form).filter((control) => !checkControl(control));
    if (wrong.length) {
      wrong[0].focus();
      return;
    }
    setDisabled(true);
    button.setAttribute('aria-busy', 'true');
    try {
      await onSubmit(readForm(form), form);
    } catch (error) {
      if (error.name !== 'AbortError') showFormError(form, error);
    } finally {
      setDisabled(false);
      button.removeAttribute('aria-busy');
      // A button loses the focus while it is disabled.
      if (form.isConnected && document.activeElement === document.body) button.focus({ preventScroll: true });
    }
  });
  return form;
}
