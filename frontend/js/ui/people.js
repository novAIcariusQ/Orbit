// People as they appear all over the interface.

import { api } from '../lib/api.js';
import { h } from '../lib/dom.js';
import { createPicker } from './picker.js';

const toOption = (person) => ({
  id: person.id, text: person.name, badge: person.github_login ? 'GitHub' : null,
});

// The shared list of assignees: GitHub members and people added by hand.
export const personPicker = ({ selected = [], ...options }) => createPicker({
  ...options,
  selected: selected.map(toOption),
  search: async (q) => (await api.get('/people/assignable', { query: { q } })).map(toOption),
});

const initials = (name) => name.split(/\s+/).map((part) => part[0]).slice(0, 2).join('').toUpperCase();

export const avatar = ({ name, avatar_url: url }) => (url
  ? h('img', { class: 'avatar', src: url, alt: '', loading: 'lazy', referrerpolicy: 'no-referrer' })
  : h('span', { class: 'avatar', 'aria-hidden': 'true' }, initials(name)));
