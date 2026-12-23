// Dates and numbers in the chosen language.

import { getLocale } from './i18n.js';

const formatters = new Map();

function dateFormatter(options) {
  const key = getLocale() + JSON.stringify(options);
  if (!formatters.has(key)) formatters.set(key, new Intl.DateTimeFormat(getLocale(), options));
  return formatters.get(key);
}

export const formatNumber = (value) => value.toLocaleString(getLocale());

export const formatDateTime = (iso) =>
  dateFormatter({ dateStyle: 'medium', timeStyle: 'short' }).format(new Date(iso));

// "2026-12-23" is a calendar day, not a moment: UTC keeps it from shifting.
export const formatDate = (iso) =>
  iso.length === 10
    ? dateFormatter({ dateStyle: 'medium', timeZone: 'UTC' }).format(new Date(`${iso}T00:00:00Z`))
    : dateFormatter({ dateStyle: 'medium' }).format(new Date(iso));

export const formatToday = () => dateFormatter({ dateStyle: 'full' }).format(new Date());

const MINUTE = 60;
const HOUR = 3600;
const DAY = 86400;
const MONTH = 30.44 * DAY;
const YEAR = 365.25 * DAY;

const startOfDay = (date) => new Date(date.getFullYear(), date.getMonth(), date.getDate());

// "Yesterday" is the calendar day before today, however many hours have passed.
export function formatRelative(iso) {
  const date = new Date(iso);
  const seconds = (date - Date.now()) / 1000;
  const age = Math.abs(seconds);
  const inWords = (value, unit, numeric = 'always') =>
    new Intl.RelativeTimeFormat(getLocale(), { numeric }).format(value, unit);
  if (age < MINUTE) return inWords(0, 'second', 'auto');
  if (age < HOUR) return inWords(Math.trunc(seconds / MINUTE), 'minute');
  if (age < DAY) return inWords(Math.trunc(seconds / HOUR), 'hour');
  if (age < MONTH) {
    const days = Math.round((startOfDay(date) - startOfDay(new Date())) / 1000 / DAY);
    return inWords(days, 'day', 'auto');
  }
  if (age < YEAR) return inWords(Math.trunc(seconds / MONTH), 'month');
  return inWords(Math.trunc(seconds / YEAR), 'year');
}
