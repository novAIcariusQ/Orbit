// The page around every screen: masthead, meta bar, tabs and the heading.

import { whenSignedOut } from '../lib/api.js';
import { closeDialogs } from './dialog.js';
import { h } from '../lib/dom.js';
import { formatToday } from '../lib/format.js';
import { getLocale, LOCALES, t, tr } from '../lib/i18n.js';
import { currentAddress, navigate, reload } from '../lib/router.js';
import { changeLocale, currentUser, forgetUser, isAdmin, signOut } from '../lib/session.js';
import { menuButton } from './menu.js';
import { emptyState, errorState, isMissing, loadingState } from './states.js';
import { toast } from './toast.js';

const TABS = [
  { section: 'backlog', href: '/backlog' },
  { section: 'people', href: '/people' },
  { section: 'graph', href: '/graph' },
  { section: 'proposals', href: '/proposals', memberHref: '/proposals/new' },
  { section: 'admin', href: '/admin', isForAdmin: true },
];
const LOADING_DELAY = 200;
const HOME = '/backlog';
const GUEST_HOME = '/proposals/new';

const main = h('main', { id: 'main', tabindex: '-1' });
const metaBar = h('div', { class: 'meta-bar' });
const tabs = h('nav', { class: 'tabs', 'aria-label': tr('nav.sections') });
let section = null;
let loadingTimer;

const languageSwitch = () =>
  h('div', { class: 'language', role: 'group', 'aria-label': tr('nav.language') }, LOCALES.map((locale) =>
    h('button', {
      type: 'button', lang: locale, 'aria-pressed': () => String(getLocale() === locale),
      onclick: () => changeLocale(locale).catch(() => toast(t('errors.offline'), { isError: true })),
    }, locale.toUpperCase())));

async function leave() {
  await signOut();
  drawFrame();
  navigate('/login');
}

function account() {
  const user = currentUser();
  if (!user) return h('a', { href: '/login' }, tr('auth.sign_in'));
  return menuButton({
    label: () => t('nav.account', { name: user.name }),
    text: user.name,
    className: 'link-button',
    items: () => [
      user.has_password && { text: tr('admin.tabs.security'), onSelect: () => navigate('/admin/security') },
      { text: tr('auth.sign_out'), onSelect: leave },
    ].filter(Boolean),
  });
}

function drawFrame() {
  metaBar.replaceChildren(
    h('span', { class: 'meta-date' }, formatToday),
    h('span', { class: 'meta-section' }, () => (section ? t(`nav.${section}`) : t('nav.tagline'))),
    languageSwitch(),
    h('span', { class: 'meta-account' }, account()));
  tabs.hidden = !currentUser();
  tabs.replaceChildren(...TABS.filter((tab) => !tab.isForAdmin || isAdmin()).map((tab) =>
    h('a', { href: isAdmin() ? tab.href : tab.memberHref ?? tab.href, 'aria-current': tab.section === section ? 'page' : null }, tr(`nav.${tab.section}`))));
}

function setTitle(title) {
  document.querySelector('title').replaceWith(h('title', null, () => `${title()} | Orbit`));
}

function show(route, title, body, actions) {
  clearTimeout(loadingTimer);
  main.removeAttribute('aria-busy');
  section = route?.section ?? null;
  drawFrame();
  setTitle(title);
  const heading = h('h1', { tabindex: '-1' }, title);
  main.replaceChildren(h('header', { class: 'page-header' }, heading, actions && h('div', { class: 'actions' }, actions)), body);
  // Without this the focus stays on a link that no longer exists.
  heading.focus({ preventScroll: true });
}

const handlers = {
  redirect(route) {
    const user = currentUser();
    if (location.pathname === '/') return user ? HOME : GUEST_HOME;
    if (!route || route.access === 'guest') return null;
    if (!user) {
      const query = new URLSearchParams({ next: currentAddress() });
      return `/login?${query}`;
    }
    if (route.access !== 'admin' || isAdmin()) return null;
    return route.section === 'proposals' ? GUEST_HOME : HOME;
  },
  leaving: closeDialogs,

  loading() {
    clearTimeout(loadingTimer);
    main.setAttribute('aria-busy', 'true');
    // A fast answer should not flash a message first.
    loadingTimer = setTimeout(() => main.replaceChildren(loadingState()), LOADING_DELAY);
  },
  ready: (route, screen) => show(route, screen.title, screen.content, screen.actions),
  failed: (route, error) => show(
    route, tr(isMissing(error) ? 'errors.missing_title' : 'errors.title'), errorState(error, reload)),
  missing: () => show(null, tr('errors.missing_title'),
    emptyState(tr('errors.missing_page'), null, h('a', { class: 'button', href: '/' }, tr('common.home')))),
};

export function installShell() {
  document.body.replaceChildren(
    h('a', { class: 'skip-link', href: '#main' }, tr('nav.skip')),
    h('header', { class: 'masthead' }, h('a', { class: 'brand', href: '/' }, 'Orbit'), metaBar),
    tabs, main);
  whenSignedOut(() => {
    if (!currentUser()) return;
    forgetUser();
    reload();
  });
  return handlers;
}

// After signing in: the frame needs the new user before the next screen.
export const signedIn = (address) => navigate(address || HOME, { replace: true });

