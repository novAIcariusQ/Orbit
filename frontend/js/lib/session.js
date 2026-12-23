// The signed-in user, or null for a guest.

import { api } from './api.js';
import { savedLocale, setLocale } from './i18n.js';

let user = null;

export const currentUser = () => user;
export const isAdmin = () => user?.role === 'admin';

export async function loadSession() {
  ({ user } = await api.get('/session'));
  return user;
}

// The profile wins over the cookie, so the choice follows the user to a new device.
export const applyInitialLocale = () => setLocale(user?.locale ?? savedLocale() ?? 'en');

export async function changeLocale(locale) {
  await setLocale(locale);
  if (!user) return;
  user.locale = locale;
  await api.patch('/session', { locale });
}

export async function signOut() {
  await api.post('/auth/logout');
  user = null;
}

export const forgetUser = () => { user = null; };
