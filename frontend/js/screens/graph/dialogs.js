// The forms of the editor. Every dialog resolves with the saved row, or with undefined
// when nothing was saved.

import { api, ApiError } from '../../lib/api.js';
import { h } from '../../lib/dom.js';
import { tr } from '../../lib/i18n.js';
import { setLeaveGuard } from '../../lib/router.js';
import { confirmLeaving, openDialog } from '../../ui/dialog.js';
import { buildForm, selectField, textArea, textField } from '../../ui/form.js';
import { personPicker } from '../../ui/people.js';
import { createPicker, searchIn } from '../../ui/picker.js';
import { departmentOptions, nodeOptions } from './filters.js';
import { nameOf } from './model.js';
import { typeName } from './type-name.js';

const NAME_LENGTH = 120;
const DEPARTMENT_TEXT = 2000;
const RELATION_TEXT = 500;

// Asks before typed text is lost, also when the browser goes back.
async function openForm({ title, fields, submit, onSubmit }) {
  let isChanged = false;
  let release = null;
  const mayClose = async () => !isChanged || confirmLeaving();
  const saved = await openDialog({
    title,
    canClose: mayClose,
    content: (close) => {
      const form = buildForm({ fields, submit, onSubmit: async (values) => close(await onSubmit(values)) });
      form.addEventListener('input', ({ target }) => {
        // Text in a search box is not yet a choice.
        if (target.getAttribute('role') === 'combobox') return;
        isChanged = true;
        release ??= setLeaveGuard(async () => {
          const isAllowed = await mayClose();
          if (isAllowed) close();
          return isAllowed;
        });
      });
      return form;
    },
  });
  release?.();
  return saved;
}

// Pickers report a choice to the form around them like any other input.
function reportChoice(picker) {
  picker.element.dispatchEvent(new Event('input', { bubbles: true }));
}

const changesOf = (before, after) =>
  Object.fromEntries(Object.entries(after).filter(([name, value]) => value !== (before[name] ?? null)));

function headPicker(head) {
  const picker = personPicker({
    label: tr('graph.head'), isSingle: true, selected: head ? [head] : [], onChange: () => reportChoice(picker),
  });
  return picker;
}

const parentField = (model, node) => {
  const inside = new Set(node ? [node, ...model.treeOf(node).map((row) => row.node)] : []);
  return selectField({
    name: 'parent_id', label: tr('graph.parent'), value: node?.department.parent_id ?? '',
    options: [
      { value: '', text: tr('graph.top_level') },
      ...departmentOptions(model.treeOf(null).filter((row) => !inside.has(row.node))),
    ],
  });
};

function departmentFields(model, node, head) {
  const { name, description } = node?.department ?? {};
  return [
    textField({ name: 'name', label: tr('graph.name'), required: true, maxlength: NAME_LENGTH, value: name, autofocus: true }),
    textArea({ name: 'description', label: tr('graph.description'), maxlength: DEPARTMENT_TEXT, rows: 4, value: description }),
    parentField(model, node),
    head.element,
  ];
}

// `place` is where the node of the new department goes: { x, y }.
export function createDepartment(model, place) {
  const head = headPicker(null);
  return openForm({
    title: tr('graph.add_department'),
    fields: departmentFields(model, null, head),
    submit: tr('graph.create_department'),
    onSubmit: (values) =>
      api.post('/graph/departments', { ...values, head_person_id: head.ids[0] ?? null, ...place }),
  });
}

export function editDepartment(model, node) {
  const { department } = node;
  const head = headPicker(department.head);
  const before = { ...department, head_person_id: department.head?.id };
  return openForm({
    title: tr('graph.edit_department'),
    fields: departmentFields(model, node, head),
    submit: tr('common.save'),
    onSubmit: async (values) => {
      const changes = changesOf(before, { ...values, head_person_id: head.ids[0] ?? null });
      return Object.keys(changes).length ? api.patch(`/graph/departments/${department.id}`, changes) : undefined;
    },
  });
}

export function addPerson(model, place) {
  const picker = personPicker({
    label: tr('graph.person'), hint: tr('graph.person_hint'), isSingle: true, isRequired: true,
    onChange: () => reportChoice(picker),
  });
  return openForm({
    title: tr('graph.add_person'),
    fields: picker.element,
    submit: tr('graph.add_person'),
    onSubmit: async () => {
      const [id] = picker.ids;
      if (model.people.has(id)) throw new ApiError(409, { code: 'person_on_graph' });
      try {
        return await api.post('/graph/people', { person_id: id, ...place });
      } catch (error) {
        // "This already exists" would leave open what exists.
        throw error.code === 'already_exists' ? new ApiError(409, { code: 'person_on_graph' }) : error;
      }
    },
  });
}

const typeField = (model, value) => selectField({
  name: 'type_id', label: tr('graph.type'), required: true, autofocus: true, value: value ?? '',
  options: [
    { value: '', text: tr('graph.choose_type') },
    ...model.types.map((type) => ({ value: type.id, text: () => typeName(type) })),
  ],
});

const relationText = (value) =>
  textArea({ name: 'description', label: tr('graph.description'), maxlength: RELATION_TEXT, rows: 3, value });

const fixedEnd = (label, node) =>
  h('div', { class: 'field' }, h('p', { class: 'label' }, label), h('p', null, nameOf(node)));

// Without `to` the dialog asks for the other node: the way to connect without dragging.
export function createEdge(model, from, to) {
  const others = nodeOptions(model.nodes.filter((node) => node !== from));
  const picker = to ? null : createPicker({
    label: tr('graph.to'), isSingle: true, isRequired: true, search: searchIn(others),
    onChange: () => reportChoice(picker),
  });
  return openForm({
    title: tr('graph.connect'),
    fields: [
      fixedEnd(tr('graph.from'), from),
      typeField(model),
      to ? fixedEnd(tr('graph.to'), to) : picker.element,
      relationText(),
    ],
    submit: tr('graph.create_relation'),
    onSubmit: (values) =>
      api.post('/graph/edges', { ...values, from_node_id: from.id, to_node_id: to?.id ?? picker.ids[0] }),
  });
}

export function editEdge(model, edge) {
  return openForm({
    title: tr('graph.edit_relation'),
    fields: [
      fixedEnd(tr('graph.from'), model.nodesById.get(edge.from_node_id)),
      typeField(model, edge.type_id),
      fixedEnd(tr('graph.to'), model.nodesById.get(edge.to_node_id)),
      relationText(edge.description),
    ],
    submit: tr('common.save'),
    onSubmit: async (values) => {
      const changes = changesOf(edge, values);
      return Object.keys(changes).length ? api.patch(`/graph/edges/${edge.id}`, changes) : undefined;
    },
  });
}
