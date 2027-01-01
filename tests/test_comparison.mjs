// SPDX-FileCopyrightText: 2027 Timur Gilmullin and Fuzzy Technologies
// SPDX-License-Identifier: Apache-2.0

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { runInNewContext } from 'node:vm';

const template = readFileSync(new URL('../quality_compare.html', import.meta.url), 'utf8');
const start = template.indexOf('  function validEntry(');
const end = template.indexOf('  function display(');
assert.ok(start > 0 && end > start);
const code = template.slice(start, end);
const first = '1'.repeat(64);
const second = '2'.repeat(64);
const original = ['complexity', first];
const changed = ['complexity', second];
const lint = ['lint', second];
const withheld = ['possible-secret', null];

function compare(rows = [original], prior = [original]) {
  const current = {
    format: 'code-pulse-review-1', repository: first, revision: 'a'.repeat(40),
    parent: 'b'.repeat(40), policy: first, rules: ['complexity', 'possible-secret', 'lint'],
    coverage: second, total: rows.length, rows
  };
  const base = { ...current, revision: current.parent, parent: '', total: prior.length, rows: prior };
  const { validate, classify } = runInNewContext(code + '\n({ validate, classify })', { current });
  assert.equal(validate(base, JSON.stringify(base)), '');
  return { base, validate, labels: Array.from(classify(base)) };
}

test('classify exact matches, changed files, withheld locations and new rules conservatively', () => {
  assert.deepEqual(compare([]).labels, []);
  assert.deepEqual(compare().labels, ['Previously seen']);
  assert.deepEqual(compare([original, changed, withheld, lint]).labels,
    ['Previously seen', 'Unclassified', 'Unclassified', 'New']);
  assert.deepEqual(compare([withheld, lint], []).labels, ['Unclassified', 'New']);
});

test('ambiguous occurrences on either side always stay visible', () => {
  assert.deepEqual(compare([original], [original, original]).labels, ['Unclassified']);
  const expected = ['Unclassified', 'Unclassified'];
  assert.deepEqual(compare([original, original], []).labels, expected);
  assert.deepEqual(compare([original, original]).labels, expected);
});

test('reject stale, incompatible or incomplete data before matching anything', () => {
  const { base, validate } = compare();
  for (const change of [
    { format: 'future' }, { repository: second }, { policy: second }, { coverage: first },
    { revision: 'c'.repeat(40) }, { parent: 'a'.repeat(40) }, { parent: false },
    { total: 2 }, { rows: [] }, { rules: [] }, { rows: [['possible-secret', first]] },
    { extra: true }, { rows: [['<div>', first]] }, { rows: [['lint', ['a']]] },
    { total: 10001, rows: Array(10001).fill(lint) }
  ]) {
    const other = { ...base, ...change };
    assert.ok(validate(other, JSON.stringify(other)));
  }
  for (const key of Object.keys(base)) {
    const other = { ...base };
    delete other[key];
    assert.ok(validate(other, JSON.stringify(other)));
  }
  const duplicate = '{"total":9,' + JSON.stringify(base).slice(1);
  assert.ok(validate(JSON.parse(duplicate), duplicate));
});
