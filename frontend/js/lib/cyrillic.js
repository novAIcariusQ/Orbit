// What counts as Cyrillic and how a field is cleaned. No page needed: see tests/.

// The same ranges as app/core/text.py.
const CYRILLIC = /[\u0400-\u052F\u1C80-\u1C8F\u2DE0-\u2DFF\uA640-\uA69F]/g;

export const hasCyrillic = (text) => text.search(CYRILLIC) !== -1;
export const removeCyrillic = (text) => text.replace(CYRILLIC, '');

// Clean and Cyrillic parts in turn, starting with a clean one (maybe empty).
export const splitCyrillic = (text) => text.split(new RegExp(`((?:${CYRILLIC.source})+)`));

// The text between the common start and the common end of the two values.
export function cleanInsertion(before, after) {
  let start = 0;
  const shortest = Math.min(before.length, after.length);
  while (start < shortest && before[start] === after[start]) start += 1;
  let end = 0;
  while (
    end < shortest - start && before[before.length - 1 - end] === after[after.length - 1 - end]
  ) end += 1;
  const inserted = after.slice(start, after.length - end);
  const cleaned = removeCyrillic(inserted);
  return {
    value: after.slice(0, start) + cleaned + after.slice(after.length - end),
    caret: start + cleaned.length,
    changed: cleaned !== inserted,
  };
}
