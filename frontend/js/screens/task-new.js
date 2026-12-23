// The page for a new task.

import { api } from '../lib/api.js';
import { h } from '../lib/dom.js';
import { t, tr } from '../lib/i18n.js';
import { navigate, setLeaveGuard } from '../lib/router.js';
import { confirmLeaving } from '../ui/dialog.js';
import { toast } from '../ui/toast.js';
import { createTaskForm } from './backlog/task-form.js';

export async function screen({ signal }) {
  const filters = await api.get('/backlog/filters', { signal });
  let release = null;

  const form = createTaskForm({
    filters,
    submit: tr('backlog.form.create'),
    onSubmit: async (data) => {
      const task = await api.post('/tasks', data);
      release?.();
      toast(t('backlog.form.created', { number: task.number }));
      if (!signal.aborted) navigate(`/backlog/tasks/${task.id}`);
    },
  });
  form.addEventListener('input', () => { release ??= setLeaveGuard(confirmLeaving); });

  return {
    title: tr('backlog.new_task'),
    content: h('div', { class: 'narrow' }, form),
  };
}
