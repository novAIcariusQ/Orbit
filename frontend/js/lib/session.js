// The signed-in user, or null for a guest.

import { api } from './api.js';
import { savedLocale, setLocale } from './i18n.js';

const CHOICE = 'orbit_locale_choice';
let user = null;

// The choice has to survive the trip to GitHub. A browser may refuse storage; the
// profile then keeps its old language.
function keepChoice(locale) {
  try {
    sessionStorage.setItem(CHOICE, locale);
  } catch { /* see above */ }
}

function takeChoice() {
  try {
    const choice = sessionStorage.getItem(CHOICE);
    sessionStorage.removeItem(CHOICE);
    return choice;
  } catch {
    return null;
  }
}

export const currentUser = () => user;
export const isAdmin = () => user?.role === 'admin';

export async function loadSession() {
  ({ user } = await api.get('/session'));
  return user;
}

export async function changeLocale(locale) {
  await setLocale(locale);
  if (!user) {
    keepChoice(locale);
    return;
  }
  user.locale = locale;
  await api.patch('/session', { locale });
}

// The profile wins over the cookie, so the choice follows the user to a new device. A
// language chosen on the way to signing in is newer than the profile.
export async function applyLocale() {
  const choice = user && takeChoice();
  await setLocale(choice ?? user?.locale ?? savedLocale() ?? 'en');
  if (!choice) return;
  user.locale = choice;
  // Not worth stopping the page: the language on the screen is right already.
  api.patch('/session', { locale: choice }).catch(() => {});
}

export async function signOut() {
  await api.post('/auth/logout');
  user = null;
}

export const forgetUser = () => { user = null; };
