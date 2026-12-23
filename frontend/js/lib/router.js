// Addresses to screens. A screen module exports:
//
//   export async function screen({ params, query, signal }) {
//     return {
//       title: tr('people.title'),   // live text for the heading, the tab and the meta bar
//       content: element,
//       update(context) {},          // optional: take a new address without a rebuild;
//                                    // return false to be rebuilt after all
//       destroy() {},                // optional: timers, graph instances
//     };
//   }
//
// `signal` aborts when the user leaves: pass it to every GET.

const routes = [];
let view = null; // { route, screen, controller }
let handlers = null;
const leaveGuards = new Set();
let turns = 0;
let isOutdated = false; // the module of the screen could not be loaded
let isStepAllowed = false; // the user agreed to the step in the history that comes next
let index = history.state?.index ?? 0;
const scrollPositions = new Map();

// '/people/:id' matches one part of the path per name.
export function addRoute(path, load, options = {}) {
  const pattern = new RegExp(`^${path.replace(/:(\w+)/g, '(?<$1>[^/]+)')}/?$`);
  routes.push({ pattern, load, ...options });
}

function match(pathname) {
  for (const route of routes) {
    const found = pathname.match(route.pattern);
    if (found) return { route, params: { ...found.groups } };
  }
  return null;
}

export const currentQuery = () => new URLSearchParams(location.search);

export const currentAddress = () => location.pathname + location.search;

// Ask before leaving a form with unsaved text. `guard` returns a promise of true
// to leave; call the returned function once the form is saved or gone.
export function setLeaveGuard(guard) {
  const entry = { guard };
  leaveGuards.add(entry);
  return () => { leaveGuards.delete(entry); };
}

async function mayLeave() {
  // Several unsaved forms with the same guard ask one question.
  for (const guard of new Set([...leaveGuards].map((entry) => entry.guard))) {
    if (!(await guard())) return false;
  }
  return true;
}

// `keepsText`: the screen takes the new address without touching what the user typed,
// for example a filter next to a half-written comment. There is nothing to ask.
export async function navigate(address, { replace = false, keepsText = false } = {}) {
  if (!keepsText && !(await mayLeave())) return;
  scrollPositions.set(index, scrollY);
  if (!replace) index += 1;
  history[replace ? 'replaceState' : 'pushState']({ index }, '', address);
  await show();
}

// A new release removes the old modules, and only a fresh page knows the new addresses.
export const reload = () => (isOutdated ? location.reload() : show({ rebuild: true }));

// True when the screen on the page took the new address. A failed update counts as
// a refusal: the rebuild that follows shows the error with a retry.
async function updated(screen, context) {
  try {
    return (await screen.update(context)) !== false;
  } catch {
    return false;
  }
}

async function show({ rebuild = false, scroll = 0 } = {}) {
  isOutdated = false;
  const turn = (turns += 1);
  const found = match(location.pathname);
  const route = found?.route;
  const context = { params: found?.params ?? {}, query: currentQuery() };

  const redirect = handlers.redirect(route);
  if (redirect) return navigate(redirect, { replace: true, keepsText: true });

  if (!rebuild && view?.screen?.update && view.route.load === route?.load) {
    const isTaken = await updated(view.screen, context);
    if (turn !== turns) return undefined; // the user has moved on meanwhile
    if (isTaken) {
      view.route = route;
      return undefined;
    }
  }

  view?.controller.abort();
  view?.screen?.destroy?.();
  // What belonged to the old page ends with it; a rebuild carries typed text over.
  if (!rebuild) {
    leaveGuards.clear();
    handlers.leaving();
  }
  const controller = new AbortController();
  const mine = { route, controller, screen: null };
  view = mine;
  handlers.loading(route);
  try {
    if (!route) return handlers.missing();
    const module = await route.load().catch((error) => {
      isOutdated = true;
      throw error;
    });
    const screen = await module.screen({ ...context, signal: controller.signal });
    if (view !== mine) {
      screen.destroy?.();
      return undefined;
    }
    mine.screen = screen;
    handlers.ready(route, screen);
    scrollTo(0, scroll);
  } catch (error) {
    if (view === mine && error.name !== 'AbortError') handlers.failed(route, error);
  }
  return undefined;
}

function onClick(event) {
  const link = event.target.closest?.('a[href]');
  const isPlain = event.button === 0
    && !(event.metaKey || event.ctrlKey || event.shiftKey || event.altKey);
  if (!link || !isPlain || event.defaultPrevented || link.target || link.hasAttribute('download')) return;
  if (link.origin !== location.origin || link.pathname.startsWith('/api/')) return;
  event.preventDefault();
  if (link.hash && link.pathname === location.pathname) {
    // Without a step in the history, which would count as leaving the page.
    document.getElementById(link.hash.slice(1))?.focus();
    return;
  }
  navigate(link.pathname + link.search);
}

async function onPopState(event) {
  const target = event.state?.index ?? 0;
  if (target === index) return;
  if (leaveGuards.size && !isStepAllowed) {
    // The address has changed already: go back to it, ask, then repeat the step.
    const step = target - index;
    history.go(-step);
    if (await mayLeave()) {
      isStepAllowed = true;
      history.go(step);
    }
    return;
  }
  isStepAllowed = false;
  scrollPositions.set(index, scrollY);
  index = target;
  show({ scroll: scrollPositions.get(index) ?? 0 });
}

export function startRouter(shellHandlers) {
  handlers = shellHandlers;
  history.scrollRestoration = 'manual';
  history.replaceState({ index }, '');
  document.addEventListener('click', onClick);
  addEventListener('popstate', onPopState);
  addEventListener('beforeunload', (event) => { if (leaveGuards.size) event.preventDefault(); });
  return show();
}
