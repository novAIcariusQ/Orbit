// Journal entries in words. Names and values the platform defines are translated,
// everything else (custom GitHub fields, names, texts) is shown as it is.

import { formatDate, formatDateTime, formatNumber } from '../../lib/format.js';
import { hasText, t } from '../../lib/i18n.js';

const ISO_DATE = /^\d{4}-\d\d-\d\d(T\d\d:\d\d.*)?$/;

function known(group, name) {
  const key = `admin.audit.${group}.${name}`;
  return hasText(key) ? t(key) : name;
}

export const entityName = (name) => known('entities', name);
export const actionName = (name) => known('actions', name);
export const fieldName = (name) => known('fields', name);

function formatText(field, text) {
  if (!ISO_DATE.test(text) || Number.isNaN(Date.parse(text))) return known(`values.${field}`, text);
  return text.includes('T') ? formatDateTime(text) : formatDate(text);
}

export function formatValue(field, value) {
  if (value === null || value.length === 0) return t('admin.audit.no_value');
  if (typeof value === 'boolean') return t(value ? 'admin.audit.yes' : 'admin.audit.no');
  if (typeof value === 'number') return formatNumber(value);
  if (Array.isArray(value)) return value.map((item) => formatValue(field, item)).join(', ');
  if (typeof value === 'object') {
    return Object.entries(value).map(([name, item]) => `${fieldName(name)}: ${formatValue(name, item)}`).join(', ');
  }
  return formatText(field, value);
}
