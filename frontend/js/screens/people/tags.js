// Free-text tags: typed and confirmed with Enter or a comma.
//
//   const skills = createTagInput({ label, hint, selected: ['python'] });
//   skills.element, skills.items
//
// Every change sends an `input` event through the form around it.

import { h } from '../../lib/dom.js';
import { t, tr } from '../../lib/i18n.js';
import { announce } from '../../ui/announcer.js';
import { field, showProblem } from '../../ui/form.js';

const MAX_TAGS = 30;
const MAX_LENGTH = 40;

export function createTagInput({ label, hint, selected }) {
  let items = [...selected];
  const chips = h('ul', { class: 'chips' });
  const input = h('input', { type: 'text', autocomplete: 'off' });

  const has = (tag) => items.some((item) => item.toLowerCase() === tag.toLowerCase());

  function change(next) {
    items = next;
    drawChips();
    // Room for one more tag may make the text in the input valid again.
    input.dispatchEvent(new Event('input', { bubbles: true }));
  }

  function drawChips() {
    chips.replaceChildren(...items.map((item) => h('li', { class: 'chip' }, item,
      h('button', {
        type: 'button', class: 'chip-remove', 'aria-label': tr('common.remove_item', { name: item }),
        onclick: () => { change(items.filter((other) => other !== item)); input.focus(); },
      }, '\u00d7'))));
  }

  // The form around the input refuses to save while the text here cannot become a tag.
  function check() {
    const text = input.value.trim();
    let problem = '';
    if (text.length > MAX_LENGTH) problem = t('people.skill_too_long', { count: MAX_LENGTH });
    else if (text && items.length >= MAX_TAGS) problem = t('people.too_many_skills', { count: MAX_TAGS });
    input.setCustomValidity(problem);
    return !problem;
  }

  // Takes one tag out of the input. False when it has to stay there.
  function confirmTag() {
    if (!check()) return false;
    const tag = input.value.trim();
    input.value = '';
    if (tag && !has(tag)) {
      change([...items, tag]);
      announce(t('people.skill_added', { name: tag }));
    }
    return true;
  }

  function confirmEach() {
    const parts = input.value.split(',');
    while (parts.length > 1) {
      input.value = parts.shift();
      if (!confirmTag()) {
        input.value = [input.value, ...parts].join(',');
        return;
      }
    }
    [input.value] = parts;
    check();
  }

  input.addEventListener('input', () => { if (input.value.includes(',')) confirmEach(); else check(); });
  input.addEventListener('blur', confirmTag);
  input.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && !event.isComposing) {
      // Enter confirms the tag and never submits the form around it.
      event.preventDefault();
      if (!confirmTag()) showProblem(input, input.validationMessage);
    } else if (event.key === 'Backspace' && !input.value && items.length) change(items.slice(0, -1));
  });

  drawChips();
  return {
    element: field({ label, hint, control: input, body: [chips, input], isOptional: true }),
    get items() { return items; },
  };
}
