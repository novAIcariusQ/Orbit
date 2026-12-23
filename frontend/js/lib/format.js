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

const UNITS = [['year', 31536000], ['month', 2592000], ['day', 86400], ['hour', 3600], ['minute', 60]];

export function formatRelative(iso) {
  const seconds = (new Date(iso) - Date.now()) / 1000;
  const relative = new Intl.RelativeTimeFormat(getLocale(), { numeric: 'auto' });
  const [unit, size] = UNITS.find(([, length]) => Math.abs(seconds) >= length) ?? ['minute', 60];
  return relative.format(Math.round(seconds / size), unit);
}
