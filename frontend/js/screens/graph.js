// The organisation graph: a canvas, the same content as a list, filters, the panel of
// the selected node and, for administrators, the editor.

import { api, errorText } from '../lib/api.js';
import { h } from '../lib/dom.js';
import { t, tr } from '../lib/i18n.js';
import { isAdmin } from '../lib/session.js';
import { announce } from '../ui/announcer.js';
import { emptyState } from '../ui/states.js';
import { toast } from '../ui/toast.js';
import { addressOf, readView } from './graph/address.js';
import { createCanvas } from './graph/canvas.js';
import { createEditor } from './graph/editor.js';
import { exportButton } from './graph/export.js';
import { createFilters } from './graph/filters.js';
import { createList } from './graph/list.js';
import { createModel } from './graph/model.js';
import { createPanel, edgeDetails, nodeDetails } from './graph/panel.js';

export async function screen({ query, signal }) {
  let model = createModel(await api.get('/graph', { signal }));
  let view = readView(query, model);
  let visible = null;
  let isEditing = false;
  const wide = matchMedia('(width >= 1024px)');

  const go = (id) => select(id, { isDirect: false });
  const canvas = createCanvas({
    onSelect: (id) => select(id),
    onMove: (positions) => editor.moved(positions),
    onConnect: (from, to) => editor.connect(model.nodesById.get(from), model.nodesById.get(to)),
  });
  const list = createList({ onSelect: go });
  const panel = createPanel({ onClose: () => go(null) });
  const filters = createFilters({
    getModel: () => model, getView: () => view, onChange: changeFilters, onFind: go,
  });
  const editor = isAdmin() && createEditor({ canvas, getModel: () => model, refresh, select: go });

  const viewButton = (isList, text) =>
    h('button', { type: 'button', class: 'button', onclick: () => setView({ isList }) }, text);
  const graphButton = viewButton(false, tr('graph.view_graph'));
  const listButton = viewButton(true, tr('graph.view_list'));
  const editButton = editor && h('button', {
    type: 'button', class: 'button', 'aria-pressed': 'false', onclick: () => setEditing(!isEditing),
  }, tr('graph.edit'));
  const empty = h('div', { class: 'graph-empty' }, emptyState(
    tr('graph.empty_title'), tr(editor ? 'graph.empty_admin' : 'graph.empty_text'),
    editor && h('button', { type: 'button', class: 'button button-primary graph-start', onclick: startGraph },
      tr('graph.add_department'))));
  const body = h('div', { class: 'graph-body' },
    h('div', { class: 'graph-main' }, canvas.element, list.element, empty), panel.element);
  const content = h('div', { class: 'graph' },
    filters.element, editor && [editor.element, editor.problem], body);

  function setView(changes) {
    if (signal.aborted) return; // a late answer must not touch the address of the next page
    view = { ...view, ...changes };
    draw();
    // The router would treat a new address as a step to another page.
    history.replaceState(history.state, '', addressOf(view));
  }

  function draw() {
    visible = model.visible(view);
    if (view.selectedId && !visible.nodeIds.has(view.selectedId) && !visible.edgeIds.has(view.selectedId)) {
      view.selectedId = null;
    }
    const isEmpty = !model.nodes.length;
    filters.element.hidden = isEmpty;
    empty.hidden = !isEmpty;
    canvas.element.hidden = isEmpty || view.isList;
    list.element.hidden = isEmpty || !view.isList;
    graphButton.setAttribute('aria-pressed', String(!view.isList));
    listButton.setAttribute('aria-pressed', String(view.isList));
    canvas.setVisible(visible);
    list.draw(model, visible);
    drawPanel();
  }

  function drawPanel() {
    const node = model.nodesById.get(view.selectedId);
    const edge = model.edgesById.get(view.selectedId);
    const options = { onSelect: go, editor: isEditing && editor };
    if (node) panel.show(nodeDetails(model, node, options));
    else if (edge) panel.show(edgeDetails(model, edge, options));
    else panel.hide();
    body.classList.toggle('has-panel', Boolean(node || edge));
    canvas.setCurrent(view.selectedId);
    list.setCurrent(view.selectedId);
    canvas.resize();
  }

  // `isDirect` is a tap on the canvas: the user is there already, so neither the focus
  // nor the view has to move.
  function select(id, { isDirect = true } = {}) {
    const previous = view.selectedId;
    if (model.nodesById.has(id) && !visible.nodeIds.has(id)) {
      setView({ departmentId: null, selectedId: id });
      filters.draw();
      toast(t('graph.filter_removed'));
    } else setView({ selectedId: id });
    const cover = wide.matches ? null : panel.element;
    if (id && !view.isList) canvas.scrollIntoSight(cover);
    if (id && isDirect) canvas.reveal(id, cover);
    if (isDirect) return;
    if (!id) {
      if (view.isList) list.focus(previous);
      else canvas.element.focus({ preventScroll: true });
      return;
    }
    canvas.centre(id, cover);
    panel.focus();
  }

  function changeFilters(changes) {
    setView(changes);
    filters.drawCount();
    if ('departmentId' in changes) canvas.fit();
    announce(t('graph.shown', { count: visible.nodeIds.size }));
  }

  function showModel() {
    canvas.setModel(model);
    filters.draw();
  }

  async function refresh() {
    let graph;
    try {
      graph = await api.get('/graph', { signal });
    } catch (error) {
      if (error.name !== 'AbortError') toast(errorText(error), { isError: true });
      return;
    }
    model = createModel(graph);
    editor.saver.keepOnly(model.nodesById);
    for (const { id, x, y } of editor.saver.unsaved.values()) Object.assign(model.nodesById.get(id), { x, y });
    if (!model.departments.has(view.departmentId)) view.departmentId = null;
    showModel();
    setView({});
  }

  function setEditing(value) {
    isEditing = value;
    editButton.setAttribute('aria-pressed', String(value));
    editor.element.hidden = !value;
    canvas.setEditing(value);
    drawPanel();
  }

  function startGraph() {
    setEditing(true);
    editor.newDepartment();
  }

  if (editor) {
    const followWidth = () => {
      editButton.hidden = !wide.matches;
      if (isEditing && !wide.matches) setEditing(false);
    };
    wide.addEventListener('change', followWidth, { signal });
    followWidth();
    editor.element.hidden = true;
  }

  // On the document: after a click on the canvas the focus is nowhere.
  document.addEventListener('keydown', ({ key, target }) => {
    const isElsewhere = target.closest('[popover]') || document.querySelector('dialog:modal');
    if (key === 'Escape' && view.selectedId && !isElsewhere) go(null);
  }, { signal });

  // The canvas has no live texts of its own.
  const language = new MutationObserver(() => canvas.setModel(model));
  language.observe(document.documentElement, { attributeFilter: ['lang'] });

  showModel();
  draw();

  return {
    title: tr('graph.title'),
    actions: [
      h('div', { class: 'switch', role: 'group', 'aria-label': tr('graph.view') }, graphButton, listButton),
      exportButton(canvas),
      editButton,
    ],
    content,
    update({ query: next }) {
      view = readView(next, model);
      filters.draw();
      setView({});
    },
    destroy() {
      if (editor) editor.saver.stop();
      language.disconnect();
      canvas.destroy();
    },
  };
}
