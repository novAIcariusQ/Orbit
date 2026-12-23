// Both languages must offer the same texts with the same placeholders, and every
// text the code asks for must exist.

import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { test } from 'node:test';

const root = new URL('../', import.meta.url);
const load = (locale) => JSON.parse(readFileSync(new URL(`locales/${locale}.json`, root), 'utf8'));

function flatten(node, prefix = '') {
  return Object.entries(node).flatMap(([key, value]) => {
    const path = prefix ? `${prefix}.${key}` : key;
    const isText = typeof value === 'string' || 'other' in value;
    return isText ? [[path, value]] : flatten(value, path);
  });
}

const placeholders = (value) =>
  [...new Set(JSON.stringify(value).match(/\{\w+\}/g) ?? [])].sort().join();

const en = new Map(flatten(load('en')));
const pt = new Map(flatten(load('pt')));

test('English and Portuguese have the same keys', () => {
  assert.deepEqual([...pt.keys()].sort(), [...en.keys()].sort());
});

test('translations use the same placeholders', () => {
  const different = [...en].filter(([key, value]) => placeholders(value) !== placeholders(pt.get(key) ?? ''));

  assert.deepEqual(different.map(([key]) => key), []);
});

test('every text used in the code exists', () => {
  const sources = readdirSync(new URL('js', root), { recursive: true })
    .filter((name) => name.endsWith('.js'))
    .map((name) => readFileSync(new URL(`js/${name.replaceAll('\\', '/')}`, root), 'utf8').replace(/^\s*\/\/.*$/gm, ''));
  const used = sources.flatMap((code) => [...code.matchAll(/\btr?\(\s*'([\w.]+)'/g)].map((found) => found[1]));

  assert.deepEqual([...new Set(used)].filter((key) => !en.has(key)), []);
});
