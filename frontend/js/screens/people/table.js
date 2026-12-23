// The directory as a table, and the marks of a person that the card shows too.

import { h } from '../../lib/dom.js';
import { tr } from '../../lib/i18n.js';
import { avatar } from '../../ui/people.js';

export const accessBadge = ({ has_access: hasAccess }) =>
  h('span', { class: hasAccess ? 'badge badge-solid' : 'badge badge-faint' },
    hasAccess ? tr('people.has_access') : tr('people.no_access'));

export const skillBadges = ({ skills }) =>
  h('ul', { class: 'badges' }, skills.map((skill) => h('li', { class: 'badge badge-faint' }, skill)));

const COLUMNS = {
  person: (person) => h('a', { class: 'person-link', href: `/people/${person.id}` },
    avatar(person), h('span', null, person.name)),
  github: (person) => person.github_login,
  job_title: (person) => person.title,
  departments: (person) => person.departments.map(({ name }) => name).join(', '),
  skills: (person) => person.skills.length > 0 && skillBadges(person),
  access: accessBadge,
};

const row = (person) => h('tr', null, Object.entries(COLUMNS).map(([key, cell]) =>
  h('td', { 'data-label': key !== 'person' && tr(`people.${key}`) }, cell(person))));

export const peopleTable = (people) => h('table', { class: 'table people-table' },
  h('thead', null, h('tr', null, Object.keys(COLUMNS).map((key) =>
    h('th', { scope: 'col' }, tr(`people.${key}`))))),
  h('tbody', null, people.map(row)));
