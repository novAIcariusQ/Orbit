// Interface texts. Every string lives in locales/en.json and locales/pt.json.

import { refreshLiveValues } from './dom.js';

export const LOCALES = ['en', 'pt'];
const COOKIE = 'orbit_locale';
const YEAR = 365 * 24 * 60 * 60;

const dictionaries = {};
let current = 'en';

async function load(locale) {
  if (dictionaries[locale]) return;
  const response = await fetch(new URL(`../../locales/${locale}.json`, import.meta.url));
  if (!response.ok) throw new Error(`Cannot load the ${locale} texts`);
  dictionaries[locale] = await response.json();
}

export const getLocale = () => current;

export function savedLocale() {
  const match = document.cookie.match(new RegExp(`(?:^|; )${COOKIE}=(\\w+)`));
  return LOCALES.includes(match?.[1]) ? match[1] : null;
}

export async function setLocale(locale) {
  await load(locale);
  current = locale;
  document.documentElement.lang = locale;
  document.cookie = `${COOKIE}=${locale}; path=/; max-age=${YEAR}; samesite=lax`;
  refreshLiveValues();
}

const lookup = (locale, key) =>
  key.split('.').reduce(
    // Keys may end with a name from the API, and "constructor" is a possible name.
    (node, part) => (typeof node === 'object' && Object.hasOwn(node, part) ? node[part] : undefined),
    dictionaries[locale],
  );

export const hasText = (key) => lookup(current, key) !== undefined;

// Plural texts are objects such as {"one": "{count} task", "other": "{count} tasks"}.
export function t(key, params = {}) {
  // Parts of the page are built before the texts arrive; they refresh when they do.
  if (!dictionaries[current]) return '';
  let text = lookup(current, key);
  if (text && typeof text === 'object') {
    text = text[new Intl.PluralRules(current).select(params.count)] ?? text.other;
  }
  if (text === undefined) {
    console.warn(`Missing ${current} text: ${key}`);
    return key;
  }
  return text.replace(/\{(\w+)\}/g, (_, name) => {
    const value = params[name];
    return typeof value === 'number' ? value.toLocaleString(current) : (value ?? '');
  });
}

// The live form for h(): the text follows the language switch.
export const tr = (key, params) => () => t(key, params);
