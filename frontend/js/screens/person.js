// The card of one person: contacts, open tasks and relations.

import { api, errorText } from '../lib/api.js';
import { h } from '../lib/dom.js';
import { getLocale, t, tr } from '../lib/i18n.js';
import { navigate, reload } from '../lib/router.js';
import { isAdmin } from '../lib/session.js';
import { timeElement } from '../lib/time.js';
import { confirmDialog } from '../ui/dialog.js';
import { avatar } from '../ui/people.js';
import { toast } from '../ui/toast.js';
import { stateBadge } from './backlog/task-list.js';
import { openPersonForm } from './people/form.js';
import { openGithubLink } from './people/link.js';
import { accessBadge, skillBadges } from './people/table.js';

// The API sends no more tasks than this.
const TASK_LIMIT = 50;
const TELEGRAM_HANDLE = /^@?([a-z]\w{4,31})$/i;

function telegramLink(value) {
  const handle = value.match(TELEGRAM_HANDLE)?.[1];
  return handle ? h('a', { href: `https://t.me/${handle}` }, value) : value;
}

const fact = (key, value) => h('div', null,
  h('dt', null, tr(`people.${key}`)),
  h('dd', null, value || h('span', { class: 'muted' }, tr('people.not_set'))));

const contacts = (person) => h('section', { class: 'panel person-card' },
  h('div', { class: 'person-marks' },
    avatar(person),
    h('span', { class: 'badge' }, tr(`people.sources.${person.github_login ? 'github' : 'manual'}`)),
    accessBadge(person)),
  h('dl', { class: 'facts person-facts' },
    fact('job_title', person.title),
    fact('departments', person.departments.map(({ name }) => name).join(', ')),
    fact('email', person.email && h('a', { href: `mailto:${person.email}` }, person.email)),
    fact('telegram', person.telegram && telegramLink(person.telegram)),
    fact('github', person.github_login
      && h('a', { href: `https://github.com/${person.github_login}` }, person.github_login)),
    fact('skills', person.skills.length > 0 && skillBadges(person))));

const taskPlace = ({ organization, repository, number }) =>
  (repository ? `${organization.login}/${repository.name} #${number}` : tr('people.draft'));

const taskItem = (task) => h('li', null,
  h('a', { href: `/backlog/tasks/${task.id}` }, task.title),
  h('p', { class: 'person-task-marks' },
    stateBadge(task),
    task.status && h('span', { class: 'badge badge-faint' }, task.status),
    h('span', { class: 'muted' }, taskPlace(task)),
    h('span', { class: 'muted' }, timeElement(task.updated_at))));

const tasks = (person) => h('section', { class: 'panel' },
  h('h2', null, tr('people.tasks')),
  person.tasks.length
    ? h('ul', { class: 'person-list' }, person.tasks.map(taskItem))
    : h('p', { class: 'muted' }, tr('people.no_tasks')),
  h('p', null, h('a', { href: `/backlog?assignee=${person.id}&state=all` }, tr('people.all_tasks'))),
  person.tasks.length === TASK_LIMIT && h('p', { class: 'muted' }, tr('people.tasks_limit', { count: TASK_LIMIT })));

function relationItem(relation, person) {
  const type = () => relation[`type_name_${getLocale()}`];
  const { directed: isDirected, outgoing: isOutgoing, other_person_id: otherId } = relation;
  const name = h('strong', null, relation.other_name);
  const other = otherId ? h('a', { href: `/people/${otherId}` }, name) : name;
  return h('li', null,
    h('p', { class: 'person-relation' },
      isDirected && h('span', { class: 'badge' }, tr(isOutgoing ? 'people.outgoing' : 'people.incoming')),
      h('span', null, isOutgoing || !isDirected
        ? [person.name, ' ', type, ' ', other]
        : [other, ' ', type, ' ', person.name])),
    relation.description && h('p', { class: 'muted' }, relation.description));
}

const relations = (person) => h('section', { class: 'panel' },
  h('h2', null, tr('people.relations')),
  person.relations.length
    ? h('ul', { class: 'person-list' }, person.relations.map((relation) => relationItem(relation, person)))
    : h('p', { class: 'muted' }, tr('people.no_relations')));

async function edit(person, departments) {
  // Skills and departments are saved as whole lists: start from what others left there.
  let fresh;
  try {
    fresh = await api.get(`/people/${person.id}`);
  } catch (error) {
    toast(errorText(error), { isError: true });
    return;
  }
  const saved = await openPersonForm({ person: fresh, departments });
  if (!saved) return;
  toast(t('people.saved'));
  reload();
}

async function link(person) {
  const merged = await openGithubLink(person);
  if (!merged) return;
  toast(t('people.link.done', { name: merged.name }));
  navigate(`/people/${merged.id}`, { replace: true });
}

async function remove(person, button) {
  const isConfirmed = await confirmDialog({
    title: tr('people.delete_title', { name: person.name }),
    text: tr('people.delete_text'),
    action: tr('people.delete'),
  });
  if (!isConfirmed) return;
  button.disabled = true;
  try {
    await api.delete(`/people/${person.id}`);
  } catch (error) {
    button.disabled = false;
    toast(errorText(error), { isError: true });
    return;
  }
  toast(t('people.deleted', { name: person.name }));
  navigate('/people', { replace: true });
}

const action = (text, onclick) => h('button', { type: 'button', class: 'button', onclick }, text);

// GitHub members come back with the next sync, so they cannot be deleted.
const adminActions = (person, departments) => [
  action(tr('common.edit'), () => edit(person, departments)),
  !person.github_login && [
    action(tr('people.link.open'), () => link(person)),
    action(tr('people.delete'), ({ currentTarget }) => remove(person, currentTarget)),
  ],
];

export async function screen({ params, signal }) {
  const [person, departments] = await Promise.all([
    api.get(`/people/${params.id}`, { signal }),
    isAdmin() ? api.get('/people/departments', { signal }) : [],
  ]);
  return {
    title: () => person.name,
    actions: isAdmin() && adminActions(person, departments),
    content: h('div', { class: 'person' }, contacts(person), tasks(person), relations(person)),
  };
}
