// Everything only an administrator does: adding, connecting, moving and deleting.

import { api, errorText } from '../../lib/api.js';
import { h } from '../../lib/dom.js';
import { t, tr } from '../../lib/i18n.js';
import { setLeaveGuard } from '../../lib/router.js';
import { confirmDialog, confirmLeaving } from '../../ui/dialog.js';
import { menuButton } from '../../ui/menu.js';
import { toast } from '../../ui/toast.js';
import { addPerson, createDepartment, createEdge, editDepartment, editEdge } from './dialogs.js';
import { freePlace } from './geometry.js';
import { NODES } from './look.js';
import { nameOf } from './model.js';
import { createPositionSaver } from './positions.js';
import { readSentence } from './sentence.js';

// `refresh()` loads the graph again, `select(id)` opens the panel of a node or relation.
export function createEditor({ canvas, getModel, refresh, select }) {
  let undoPositions = null;
  let failure = null;
  let releaseGuard = () => {};

  const status = h('p', { class: 'muted graph-status', role: 'status' });
  const problem = h('div', { class: 'graph-problem', role: 'alert', hidden: true });

  const saver = createPositionSaver({
    send: (positions) => api.put('/graph/positions', positions),
    onState(state, error) {
      failure = state === 'failed' ? error : null;
      problem.hidden = !failure;
      problem.replaceChildren(...(failure ? [
        h('p', null, tr('graph.not_saved'), ' ', () => errorText(error)),
        h('button', { type: 'button', class: 'button', onclick: retry }, tr('graph.save_again')),
      ] : []));
      status.replaceChildren(state === 'failed' ? '' : h('span', null, tr(`graph.saving.${state}`)));
      protect();
    },
  });

  function protect() {
    releaseGuard();
    releaseGuard = () => {};
    if (saver.unsaved.size) releaseGuard = setLeaveGuard(async () => (await saver.flush()) || confirmLeaving());
  }

  async function retry() {
    // One deleted node fails the whole request: find out which are left.
    if (failure.status === 404) await refresh();
    await saver.flush();
  }

  function setUndo(positions) {
    undoPositions = positions;
    undoButton.hidden = !positions;
  }

  function keep(positions) {
    for (const { id, x, y } of positions) Object.assign(getModel().nodesById.get(id), { x, y });
    saver.add(positions);
  }

  function moved(positions) {
    setUndo(null);
    keep(positions);
  }

  function arrange(layout) {
    const before = canvas.positions();
    keep(canvas.arrange(layout));
    setUndo(before);
  }

  function undo() {
    // Somebody else may have deleted a node since.
    const positions = undoPositions.filter(({ id }) => getModel().nodesById.has(id));
    canvas.place(positions);
    moved(positions);
    arrangeButton.focus();
  }

  // Runs a dialog and shows what it saved.
  async function change(open, message) {
    const saved = await open();
    protect();
    if (!saved) return;
    setUndo(null);
    await refresh();
    toast(message(saved));
    select(saved.id);
  }

  const placeFor = (kind) => freePlace({ ...canvas.centreOfView(), ...NODES[kind] }, canvas.boxes());

  const newDepartment = () => change(
    () => createDepartment(getModel(), placeFor('department')),
    (node) => t('graph.department_created', { name: nameOf(node) }));

  const newPerson = () => change(
    () => addPerson(getModel(), placeFor('person')),
    (node) => t('graph.person_added', { name: nameOf(node) }));

  const connect = (from, to) => change(
    () => createEdge(getModel(), from, to), () => t('graph.relation_created'));

  async function remove(event, { question, path, message, next }) {
    const button = event.currentTarget;
    if (!(await confirmDialog(question))) return;
    button.disabled = true;
    try {
      await api.delete(path);
    } catch (error) {
      button.disabled = false;
      toast(errorText(error), { isError: true });
      // Somebody else was faster: show what is left.
      if (error.status === 404) await refresh();
      return;
    }
    setUndo(null);
    await refresh();
    toast(message);
    select(next);
  }

  function childrenText(node) {
    const count = getModel().childrenOf(node).length;
    const parent = getModel().parentOf(node);
    if (!count) return '';
    return parent ? t('graph.children_move', { count, parent: nameOf(parent) }) : t('graph.children_to_top', { count });
  }

  const removeDepartment = (event, node) => remove(event, {
    question: {
      title: tr('graph.delete_department_title', { name: nameOf(node) }),
      text: () => [t('graph.delete_department_text'), childrenText(node), t('graph.cannot_undo')].filter(Boolean).join(' '),
      action: tr('graph.delete_department'),
    },
    path: `/graph/nodes/${node.id}`,
    message: t('graph.department_deleted', { name: nameOf(node) }),
    next: null,
  });

  const removePerson = (event, node) => remove(event, {
    question: {
      title: tr('graph.remove_person_title', { name: nameOf(node) }),
      text: tr('graph.remove_person_text'),
      action: tr('graph.remove_person'),
    },
    path: `/graph/nodes/${node.id}`,
    message: t('graph.person_removed', { name: nameOf(node) }),
    next: null,
  });

  const removeEdge = (event, edge, next) => remove(event, {
    question: {
      title: tr('graph.delete_relation_title'),
      text: () => `${readSentence(getModel(), edge)}. ${t('graph.cannot_undo')}`,
      action: tr('graph.delete_relation'),
    },
    path: `/graph/edges/${edge.id}`,
    message: t('graph.relation_deleted'),
    next,
  });

  const button = (text, onclick, label) =>
    h('button', { type: 'button', class: 'button', 'aria-label': label, onclick }, text);

  const arrangeButton = menuButton({
    label: tr('graph.arrange'),
    text: tr('graph.arrange'),
    items: () => [
      { text: tr('graph.layouts.hierarchy'), onSelect: () => arrange('hierarchy') },
      { text: tr('graph.layouts.force'), onSelect: () => arrange('force') },
    ],
  });
  const undoButton = button(tr('graph.undo'), undo);
  undoButton.hidden = true;

  return {
    element: h('div', { class: 'graph-editor' },
      h('div', { class: 'actions' },
        button(tr('graph.add_department'), newDepartment), button(tr('graph.add_person'), newPerson),
        arrangeButton, undoButton),
      status,
      h('p', { class: 'muted graph-hint' }, tr('graph.edit_hint'))),
    problem,
    saver,
    moved,
    newDepartment,
    connect,
    nodeActions: (node) => h('div', { class: 'actions' },
      node.department && button(tr('graph.edit_department'), () => change(
        () => editDepartment(getModel(), node), (saved) => t('graph.department_saved', { name: nameOf(saved) }))),
      button(tr('graph.connect_to'), () => connect(node)),
      node.department
        ? button(tr('graph.delete_department'), (event) => removeDepartment(event, node))
        : button(tr('graph.remove_person'), (event) => removePerson(event, node))),
    // `next` is what stays selected after the relation is gone.
    edgeActions: (edge, next = null) => h('div', { class: 'actions' },
      button(tr('common.edit'), () => change(
        () => editEdge(getModel(), edge), () => t('graph.relation_saved')),
      () => t('graph.edit_named', { name: readSentence(getModel(), edge) })),
      button(tr('common.delete'), (event) => removeEdge(event, edge, next),
        () => t('graph.delete_named', { name: readSentence(getModel(), edge) }))),
  };
}
