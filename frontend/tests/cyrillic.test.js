// The rules that decide what may stay in a field. Run: node --test frontend/tests

import assert from 'node:assert/strict';
import { test } from 'node:test';

import { cleanInsertion, splitCyrillic } from '../js/lib/cyrillic.js';

const WORD = '\u0442\u0435\u0441\u0442';

test('pasting mixed text keeps the Latin part and puts the caret after it', () => {
  const result = cleanInsertion('ab', `aX${WORD}Yb`);

  assert.deepEqual(result, { value: 'aXYb', caret: 3, changed: true });
});

test('Cyrillic imported from GitHub survives edits around it', () => {
  const result = cleanInsertion(`${WORD} fix`, `${WORD} fixed`);

  assert.deepEqual([result.value, result.changed], [`${WORD} fixed`, false]);
});

test('new Cyrillic next to imported Cyrillic is removed', () => {
  assert.equal(cleanInsertion(`${WORD} fix`, `${WORD} \u0439fix`).value, `${WORD} fix`);
});

test('accented Portuguese letters pass', () => {
  const text = 'cora\u00e7\u00e3o \u00e9 \u00f5';

  assert.equal(cleanInsertion('', text).value, text);
});

test('marked parts always have an odd position', () => {
  assert.deepEqual(splitCyrillic(`${WORD} a ${WORD}`), ['', WORD, ' a ', WORD, '']);
});
