// The decision of an administrator. A proposed task is approved by creating it.

import { api } from '../../lib/api.js';
import { h } from '../../lib/dom.js';
import { t, tr } from '../../lib/i18n.js';
import { reload } from '../../lib/router.js';
import { confirmLeaving, openDialog } from '../../ui/dialog.js';
import { buildForm } from '../../ui/form.js';
import { toast } from '../../ui/toast.js';
import { longText } from './long-text.js';
import { protectText } from './protect-text.js';

const COMMENT_MAX = 2000;
// The last one offered becomes the main button.
const DECISIONS = ['declined', 'on_hold', 'approved'];
const NEEDS_COMMENT = ['declined', 'on_hold'];

// The task travels inside the decision, so its fields come back as "task.title".
function asTaskError(error) {
  const fields = Object.entries(error.fields ?? {}).map(([name, code]) => [name.replace(/^task\./, ''), code]);
  return Object.defineProperty(error, 'fields', { value: Object.fromEntries(fields) });
}

// Does not wait for the dialog to close: until this ends the form behind stays disabled
// and could not take the focus back.
async function openTaskDialog({ title, body }, { send, onClose }) {
  // Most decisions create no task, so its form is loaded only here.
  const [{ createTaskForm }, filters] = await Promise.all([
    import('../backlog/task-form.js'), api.get('/backlog/filters'),
  ]);
  let isChanged = false;
  openDialog({
    title: tr('proposals.create_task'),
    kind: 'dialog dialog-wide',
    canClose: () => !isChanged || confirmLeaving(),
    content: (close) => {
      const form = createTaskForm({
        filters,
        initial: { title, body },
        submit: tr('proposals.create_and_approve'),
        onSubmit: async (task) => {
          try {
            await send(task);
          } catch (error) {
            throw asTaskError(error);
          }
          close();
        },
      });
      form.addEventListener('input', () => { isChanged = true; });
      return form;
    },
  }).then(onClose);
}

export function decisionPanel(proposal) {
  const offered = DECISIONS.filter((status) => status !== proposal.status);
  const main = offered.pop();
  const isTaskNeeded = proposal.type === 'task' && !proposal.created_task_id;
  const buttonText = (status) =>
    tr(status === 'approved' && isTaskNeeded ? 'proposals.approve_task' : `proposals.decide.${status}`);
  const others = offered.map((status) =>
    h('button', { type: 'submit', class: 'button', value: status }, buttonText(status)));
  let chosen = main;

  const send = async (status, comment, task) => {
    await api.post(`/proposals/${proposal.id}/decision`, { to_status: status, comment, task });
    release();
    toast(t(`proposals.decided.${status}`));
    reload();
  };

  const form = buildForm({
    fields: longText({
      name: 'comment', label: tr('proposals.comment'), hint: tr('proposals.comment_hint'), max: COMMENT_MAX, rows: 5,
    }),
    extraActions: others,
    submit: buttonText(main),
    onSubmit: async ({ comment }) => {
      const status = chosen;
      others.forEach((button) => { button.disabled = true; });
      try {
        if (status === 'approved' && isTaskNeeded) {
          await openTaskDialog(proposal, {
            send: (task) => send(status, comment, task),
            onClose: () => form.querySelector('.button-primary').focus(),
          });
        } else await send(status, comment);
      } finally {
        others.forEach((button) => { button.disabled = false; });
      }
    },
  });
  // Capture: which button was pressed decides what the form checks next.
  form.addEventListener('submit', ({ submitter }) => {
    chosen = submitter.value || main;
    form.elements.comment.required = NEEDS_COMMENT.includes(chosen);
  }, true);
  const release = protectText(form);

  return h('section', { class: 'panel' },
    h('h2', null, tr(proposal.status === 'new' ? 'proposals.decision' : 'proposals.change_decision')),
    form);
}
