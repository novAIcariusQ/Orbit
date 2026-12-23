import { getLocale } from '../../lib/i18n.js';

// Relation types carry their name in both languages.
export const typeName = (type) => (getLocale() === 'pt' ? type.name_pt : type.name_en);
