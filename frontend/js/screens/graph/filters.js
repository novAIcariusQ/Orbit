// Search and filters. The relation filter is the legend at the same time.

import { h, svg } from '../../lib/dom.js';
import { t, tr } from '../../lib/i18n.js';
import { openDialog } from '../../ui/dialog.js';
import { checkbox, field } from '../../ui/form.js';
import { createPicker, searchIn } from '../../ui/picker.js';
import { GREY, INK, LINES } from './look.js';
import { nameOf } from './model.js';
import { typeName } from './type-name.js';

const INDENT = '\u2014 ';

export const departmentOptions = (tree) =>
  tree.map(({ node, depth }) => ({ value: node.department.id, text: INDENT.repeat(depth) + nameOf(node) }));

export const nodeOptions = (nodes) => nodes
  .map((node) => ({ id: node.id, text: nameOf(node), badge: tr(`graph.kinds.${node.kind}`) }))
  .sort((one, other) => one.text.localeCompare(other.text));

function lineSample({ line, isDirected }) {
  const { width, dash } = LINES[line];
  const isNesting = line === 'contains';
  return svg('svg', { class: 'graph-sample', viewBox: '0 0 48 16', 'aria-hidden': 'true' },
    svg('path', {
      d: `M0 8H${isDirected ? 40 : 48}`, fill: 'none', stroke: isNesting ? GREY : INK,
      'stroke-width': width, 'stroke-dasharray': dash?.join(' '),
    }),
    isDirected && svg('path', { d: 'M36 2 48 8 36 14Z', fill: INK }),
    isNesting && svg('circle', { cx: 6, cy: 8, r: 5, fill: GREY }));
}

// `view` is the current { departmentId, hiddenTypes }; `onChange(changes)` asks for a new one.
export function createFilters({ getModel, getView, onChange, onFind }) {
  const search = createPicker({
    label: tr('graph.search'),
    isSingle: true,
    search: (text) => searchIn(nodeOptions(getModel().nodes))(text),
    onChange: ([found]) => {
      if (!found) return;
      search.set([]);
      onFind(found.id);
    },
  });

  function departmentFilter() {
    const select = h('select', {
      value: getView().departmentId ?? '', onchange: () => onChange({ departmentId: select.value || null }),
    },
      h('option', { value: '' }, tr('graph.all_departments')),
      departmentOptions(getModel().treeOf(null)).map(({ value, text }) => h('option', { value }, text)));
    return field({ label: tr('graph.department'), control: select });
  }

  function toggleType(id, isShown) {
    const hiddenTypes = new Set(getView().hiddenTypes);
    if (isShown) hiddenTypes.delete(id);
    else hiddenTypes.add(id);
    onChange({ hiddenTypes });
  }

  const typeFilter = () => h('fieldset', { class: 'graph-types' },
    h('legend', null, tr('graph.relations')),
    getModel().types.map((type) => checkbox({
      label: [lineSample({ line: type.line_style, isDirected: type.directed }), h('span', null, () => typeName(type))],
      checked: !getView().hiddenTypes.has(type.id),
      onchange: ({ target }) => toggleType(type.id, target.checked),
    })),
    h('p', { class: 'graph-legend' }, lineSample({ line: 'contains' }), h('span', null, tr('graph.contains'))));

  const inline = h('div', { class: 'graph-filters' });
  const openDrawer = async () => {
    await openDialog({
      title: tr('graph.filters'),
      kind: 'drawer',
      content: (close) => [
        departmentFilter(), typeFilter(),
        h('button', { type: 'button', class: 'button button-primary', onclick: () => close() }, tr('graph.show_graph')),
      ],
    });
    draw();
  };
  const drawerButton = h('button', { type: 'button', class: 'button graph-drawer', onclick: openDrawer });

  function drawCount() {
    const count = getView().hiddenTypes.size + (getView().departmentId ? 1 : 0);
    drawerButton.replaceChildren(h('span', null, () => (count
      ? t('graph.filters_active', { count }) : t('graph.filters'))));
  }

  function draw() {
    inline.replaceChildren(departmentFilter(), typeFilter());
    drawCount();
  }

  return {
    element: h('div', { class: 'graph-tools', role: 'search' }, search.element, drawerButton, inline),
    draw,
    drawCount,
  };
}
