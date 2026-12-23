// Search and filters of the directory. Their state lives in the address.

import { debounce, h } from '../../lib/dom.js';
import { t, tr } from '../../lib/i18n.js';
import { currentQuery } from '../../lib/router.js';
import { openDialog } from '../../ui/dialog.js';
import { field } from '../../ui/form.js';

const SEARCH_DELAY = 250;
const SOURCES = ['github', 'manual'];
const FILTERS = ['source', 'department'];

const select = ({ name, label, options, onChange }) => field({
  label,
  control: h('select', {
    name, value: currentQuery().get(name) ?? '', onchange: ({ target }) => onChange(name, target.value),
  }, options.map(({ value, text }) => h('option', { value }, text))),
});

// `onChange(name, value)` is called with the name of the parameter in the address.
export function createFilters({ departments, onChange }) {
  const selects = () => [
    select({
      name: 'source',
      label: tr('people.source'),
      options: [
        { value: '', text: tr('people.any_source') },
        ...SOURCES.map((value) => ({ value, text: tr(`people.sources.${value}`) })),
      ],
      onChange,
    }),
    departments.length > 0 && select({
      name: 'department',
      label: tr('people.department'),
      options: [
        { value: '', text: tr('people.any_department') },
        ...departments.map(({ id, name }) => ({ value: id, text: name })),
      ],
      onChange,
    }),
  ];

  const search = h('input', {
    type: 'search', autocomplete: 'off', maxlength: 200, value: currentQuery().get('q'),
    oninput: debounce(() => onChange('q', search.value.trim()), SEARCH_DELAY),
  });
  const inline = h('div', { class: 'people-selects' }, selects());

  const openDrawer = () => openDialog({
    title: tr('people.filters'),
    kind: 'drawer',
    content: (close) => [
      selects(),
      h('button', { type: 'button', class: 'button button-primary', onclick: () => close() },
        tr('people.show_results')),
    ],
  });
  const drawerButton = h('button', { type: 'button', class: 'button people-drawer', onclick: openDrawer });

  function sync() {
    const query = currentQuery();
    const q = query.get('q') ?? '';
    if (search.value.trim() !== q) search.value = q;
    for (const control of inline.querySelectorAll('select')) control.value = query.get(control.name) ?? '';
    const count = FILTERS.filter((name) => query.has(name)).length;
    drawerButton.replaceChildren(h('span', null, () => (count
      ? t('people.filters_active', { count }) : t('people.filters'))));
  }

  sync();
  return {
    element: h('div', { class: 'people-filters', role: 'search' },
      field({ label: tr('people.search'), control: search }), drawerButton, inline),
    sync,
  };
}
