// Types of relations in the org graph: names in both languages and how the line looks.

import { api } from '../../lib/api.js';
import { h, svg } from '../../lib/dom.js';
import { getLocale, t, tr } from '../../lib/i18n.js';
import { confirmDialog, openDialog } from '../../ui/dialog.js';
import { buildForm, checkbox, textField } from '../../ui/form.js';
import { toast } from '../../ui/toast.js';
import { dataRow, dataTable, intro, requestButton } from './parts.js';

const COLUMNS = [
  tr('admin.relations.name_en'), tr('admin.relations.name_pt'), tr('admin.relations.direction'),
  tr('admin.relations.line'), tr('admin.actions'),
];
const LINE_STYLES = ['solid', 'dashed', 'thick'];
const NAME_LENGTH = 120;

const nameOf = (type) => (getLocale() === 'pt' ? type.name_pt : type.name_en);

const lineSample = (style, isDirected) =>
  svg('svg', { class: `line-sample line-${style}`, viewBox: '0 0 72 16', 'aria-hidden': 'true' },
    svg('line', { x1: 0, y1: 8, x2: isDirected ? 60 : 72, y2: 8 }),
    isDirected && svg('path', { d: 'M58 1 72 8 58 15z' }));

const lineChoice = (selected) => h('fieldset', { class: 'line-choice' },
  h('legend', null, tr('admin.relations.line')),
  LINE_STYLES.map((style) => h('label', { class: 'checkbox' },
    h('input', { type: 'radio', name: 'line_style', value: style, checked: style === selected }),
    lineSample(style),
    h('span', null, tr(`admin.relations.styles.${style}`)))));

const typeForm = ({ type, submit, save }) => buildForm({
  fields: [
    textField({
      name: 'name_en', label: tr('admin.relations.name_en'), hint: tr('admin.relations.name_hint'),
      required: true, maxlength: NAME_LENGTH, value: type?.name_en, autofocus: true,
    }),
    textField({
      name: 'name_pt', label: tr('admin.relations.name_pt'), required: true, maxlength: NAME_LENGTH, value: type?.name_pt,
    }),
    checkbox({ name: 'directed', label: tr('admin.relations.directed_label'), checked: type?.directed ?? true }),
    lineChoice(type?.line_style ?? 'solid'),
  ],
  submit,
  onSubmit: save,
});

const askNewType = () => openDialog({
  title: tr('admin.relations.create'),
  content: (close) => typeForm({
    submit: tr('admin.relations.create'),
    save: async (values) => close(await api.post('/graph/relation-types', values)),
  }),
});

const askChanges = (type) => openDialog({
  title: tr('admin.relations.edit'),
  content: (close) => typeForm({
    type,
    submit: tr('common.save'),
    save: async (values) => {
      const changes = Object.entries(values).filter(([name, value]) => value !== type[name]);
      if (!changes.length) close();
      else close(await api.patch(`/graph/relation-types/${type.id}`, Object.fromEntries(changes)));
    },
  }),
});

const explainInUse = (type) => openDialog({
  title: tr('admin.relations.in_use_title', { name: nameOf(type) }),
  content: () => h('p', null, tr('errors.in_use')),
});

function typeRow(type) {
  // The name follows the language, so it is read each time.
  const named = (key) => () => t(key, { name: nameOf(type) });

  async function edit() {
    const saved = await askChanges(type);
    if (!saved) return;
    const next = typeRow(saved);
    row.replaceWith(next);
    next.querySelector('button').focus();
    toast(t('admin.relations.saved', { name: nameOf(saved) }));
  }

  async function remove() {
    const isSure = await confirmDialog({
      title: named('admin.relations.delete_title'),
      text: tr('admin.relations.delete_text'),
      action: tr('admin.relations.delete'),
    });
    if (!isSure) return;
    try {
      await api.delete(`/graph/relation-types/${type.id}`);
    } catch (error) {
      if (error.code !== 'in_use') throw error;
      await explainInUse(type);
      return;
    }
    row.remove();
    toast(t('admin.relations.deleted', { name: nameOf(type) }));
  }

  const row = dataRow(COLUMNS, [
    [h('strong', { lang: 'en' }, type.name_en), ' ',
      type.is_builtin && h('span', { class: 'badge badge-faint' }, tr('admin.relations.builtin'))],
    h('span', { lang: 'pt' }, type.name_pt),
    tr(type.directed ? 'admin.relations.directed' : 'admin.relations.undirected'),
    h('span', { class: 'line-cell' },
      lineSample(type.line_style, type.directed), h('span', null, tr(`admin.relations.styles.${type.line_style}`))),
    h('div', { class: 'row-actions' },
      requestButton({ text: tr('common.edit'), label: named('admin.relations.edit_name'), run: edit }),
      !type.is_builtin && requestButton({ text: tr('common.delete'), label: named('admin.delete_name'), run: remove })),
  ]);
  return row;
}

export async function tab({ signal }) {
  const types = await api.get('/graph/relation-types', { signal });
  const table = dataTable(tr('admin.tabs.relations'), COLUMNS, types.map(typeRow));

  async function create() {
    const type = await askNewType();
    if (!type) return;
    table.tBodies[0].append(typeRow(type));
    toast(t('admin.relations.created', { name: nameOf(type) }));
  }

  return {
    content: [
      intro(tr('admin.relations.intro'),
        h('button', { type: 'button', class: 'button button-primary', onclick: create }, tr('admin.relations.create'))),
      table,
    ],
  };
}
