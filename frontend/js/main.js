// Start of the interface: the list of screens and the first page.

import { setLocale } from './lib/i18n.js';
import { addRoute, startRouter } from './lib/router.js';
import { applyInitialLocale, loadSession } from './lib/session.js';
import { installAnnouncer } from './ui/announcer.js';
import { installCyrillicBan } from './ui/cyrillic-ban.js';
import { installShell } from './ui/shell.js';
import { errorState } from './ui/states.js';

const guest = { access: 'guest' };
const backlog = { access: 'member', section: 'backlog' };
const people = { access: 'member', section: 'people' };
const proposals = { access: 'admin', section: 'proposals' };

addRoute('/login', () => import('./screens/login.js'), guest);
addRoute('/login/email', () => import('./screens/login-email.js'), guest);
addRoute('/admin/login', () => import('./screens/admin-login.js'), guest);
addRoute('/t/:token', () => import('./screens/guest-task.js'), guest);
addRoute('/p/:token', () => import('./screens/proposal-status.js'), guest);
addRoute('/proposals/new', () => import('./screens/proposal-form.js'), { access: 'guest', section: 'proposals' });

const list = () => import('./screens/backlog.js');
addRoute('/backlog', list, backlog);
addRoute('/backlog/tasks/:id', list, backlog);
addRoute('/backlog/new', () => import('./screens/task-new.js'), backlog);
addRoute('/backlog/board', () => import('./screens/board.js'), backlog);
addRoute('/backlog/board/:projectId', () => import('./screens/board.js'), backlog);

addRoute('/people', () => import('./screens/people.js'), people);
addRoute('/people/:id', () => import('./screens/person.js'), people);
addRoute('/graph', () => import('./screens/graph.js'), { access: 'member', section: 'graph' });
addRoute('/proposals', () => import('./screens/proposals.js'), proposals);
addRoute('/proposals/:id', () => import('./screens/proposal.js'), proposals);

const admin = () => import('./screens/admin.js');
addRoute('/admin', admin, { access: 'admin', section: 'admin' });
addRoute('/admin/:tab', admin, { access: 'admin', section: 'admin' });

async function start() {
  try {
    await loadSession();
    await applyInitialLocale();
  } catch (error) {
    await setLocale('en');
    document.body.replaceChildren(errorState(error, () => location.reload()));
    return;
  }
  const handlers = installShell();
  installAnnouncer();
  installCyrillicBan();
  await startRouter(handlers);
}

start();
