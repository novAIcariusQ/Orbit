// The dialog that creates or edits a card. Resolves with the saved person, or with
// undefined when nothing was saved.

import { api } from '../../lib/api.js';
import { hasCyrillic } from '../../lib/cyrillic.js';
import { h } from '../../lib/dom.js';
import { tr } from '../../lib/i18n.js';
import { setLeaveGuard } from '../../lib/router.js';
import { confirmLeaving, openDialog } from '../../ui/dialog.js';
import { buildForm, readForm, textField } from '../../ui/form.js';
import { createPicker, searchIn } from '../../ui/picker.js';
import { createTagInput } from './tags.js';

const BLANK = { name: null, email: null, telegram: null, title: null, skills: [], departments: [] };

const toOption = ({ id, name }) => ({ id, text: name });
const isSame = (one, other) => JSON.stringify(one ?? null) === JSON.stringify(other ?? null);

// A name from GitHub may hold Cyrillic, and an input would block saving until it is
// removed. The other fields must stay editable, so the input appears only on request.
function nameField(name) {
  const input = () => textField({
    name: 'name', label: tr('people.name'), required: true, maxlength: 120, value: name, autofocus: !name,
  });
  if (!hasCyrillic(name ?? '')) return input();
  const change = () => {
    const replacement = input();
    row.replaceWith(replacement);
    replacement.querySelector('input').focus();
  };
  const row = h('div', { class: 'field person-name' },
    h('p', { class: 'label' }, tr('people.name')),
    h('p', null, name),
    h('button', { type: 'button', class: 'button', onclick: change }, tr('people.change_name')));
  return row;
}

function createEditor({ person, departments, close }) {
  const saved = person ?? BLANK;
  let release = () => {};

  const skills = createTagInput({
    label: tr('people.skills'), hint: tr('people.skills_hint'), selected: saved.skills,
  });
  const picker = createPicker({
    label: tr('people.departments'),
    selected: saved.departments.map(toOption),
    search: searchIn(departments.map(toOption)),
    onChange: () => protect(),
  });

  const readChanges = () => {
    const before = { ...saved, department_ids: saved.departments.map(({ id }) => id) };
    const after = { ...readForm(form), skills: skills.items, department_ids: picker.ids };
    return Object.fromEntries(Object.entries(after).filter(([name, value]) => !isSame(value, before[name])));
  };
  const hasChanges = () => Object.keys(readChanges()).length > 0;
  const mayClose = async () => !hasChanges() || confirmLeaving();

  function protect() {
    release = setLeaveGuard(async () => {
      const isAllowed = await mayClose();
      if (isAllowed) close();
      return isAllowed;
    });
  }

  const form = buildForm({
    class: 'form person-form',
    fields: [
      nameField(saved.name),
      textField({ name: 'title', label: tr('people.job_title'), maxlength: 120, value: saved.title }),
      textField({ name: 'email', type: 'email', label: tr('people.email'), value: saved.email }),
      textField({
        name: 'telegram', label: tr('people.telegram'), hint: tr('people.telegram_hint'), maxlength: 64,
        value: saved.telegram,
      }),
      departments.length > 0 && picker.element,
      skills.element,
    ],
    submit: person ? tr('people.save') : tr('people.create'),
    onSubmit: async () => {
      if (!person) close(await api.post('/people', readChanges()));
      else if (hasChanges()) close(await api.patch(`/people/${person.id}`, readChanges()));
      else close();
    },
  });
  form.addEventListener('input', protect);
  return { form, mayClose, release: () => release() };
}

export async function openPersonForm({ person, departments }) {
  let editor;
  const result = await openDialog({
    title: person ? tr('people.edit_title') : tr('people.new'),
    content: (close) => {
      editor = createEditor({ person, departments, close });
      return editor.form;
    },
    canClose: () => editor.mayClose(),
  });
  editor.release();
  return result;
}
