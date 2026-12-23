import { h } from './dom.js';
import { formatDateTime, formatRelative } from './format.js';

export const timeElement = (iso) =>
  h('time', { datetime: iso, title: () => formatDateTime(iso) }, () => formatRelative(iso));
