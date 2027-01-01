// SPDX-FileCopyrightText: 2027 Timur Gilmullin and Fuzzy Technologies
// SPDX-License-Identifier: Apache-2.0

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { runInNewContext } from 'node:vm';

const template = readFileSync(new URL('../quality.html', import.meta.url), 'utf8');
const script = template.split('<script>')[1].split('</script>')[0];
const context = {
  document: { querySelector: () => ({ children: [] }) },
};
const { countView, fileExclusionKey } = runInNewContext(script + '\n({ countView, fileExclusionKey })', context);

function makeRows(count, category, rule, file) {
  const exclusionKeys = ['category:' + category, 'rule:' + rule];
  if (file) exclusionKeys.push('file:' + file);
  return Array.from({ length: count }, () => ({ filtered: false, exclusionKeys }));
}

function largeReport() {
  return [
    ...makeRows(454, 'complexity', 'python-complexity', 'shared.py'),
    ...makeRows(108, 'duplicates', 'python-duplicate', 'shared.py'),
    ...makeRows(25, 'lint', 'ruff-F401', 'helpers.py'),
    ...makeRows(18, 'secrets', 'possible-secret'),
  ];
}

function counts(rows, keys = []) {
  return { ...countView(rows, new Set(keys)) };
}

test('the empty report and an empty selection preserve the findings', () => {
  assert.deepEqual(counts([]), {
    filtered: 0, excluded: 0, overlap: 0, hidden: 0, matching: 0,
  });
  const rows = makeRows(1, 'duplicates', 'python-duplicate', 'example.py');
  assert.deepEqual(counts(rows), {
    filtered: 0, excluded: 0, overlap: 0, hidden: 0, matching: 1,
  });
  assert.deepEqual(counts(rows, ['file:example.py']), {
    filtered: 0, excluded: 1, overlap: 0, hidden: 1, matching: 0,
  });
});

test('category, rule and file overlaps count each occurrence once', () => {
  const rows = largeReport();
  for (const row of rows) row.filtered = !row.exclusionKeys.includes('category:duplicates');
  assert.deepEqual(counts(rows), {
    filtered: 497, excluded: 0, overlap: 0, hidden: 497, matching: 108,
  });
  assert.deepEqual(counts(rows, ['category:duplicates', 'rule:python-duplicate']), {
    filtered: 497, excluded: 108, overlap: 0, hidden: 605, matching: 0,
  });
  assert.deepEqual(counts(rows, ['category:duplicates', 'file:shared.py']), {
    filtered: 497, excluded: 562, overlap: 454, hidden: 605, matching: 0,
  });
  assert.deepEqual(counts(rows), {
    filtered: 497, excluded: 0, overlap: 0, hidden: 497, matching: 108,
  });
});

test('file selection cannot pick a redacted location', () => {
  const rows = largeReport();
  assert.deepEqual(counts(rows, ['file:shared.py', 'file:helpers.py']), {
    filtered: 0, excluded: 587, overlap: 0, hidden: 587, matching: 18,
  });
  assert.equal(counts(rows, ['file:Redacted locations']).matching, 605);
});

test('selecting all categories leaves zero matches while retaining 605 source rows', () => {
  const rows = largeReport();
  const categories = new Set(rows.map(row => row.exclusionKeys[0]));
  assert.deepEqual(counts(rows, categories), {
    filtered: 0, excluded: 605, overlap: 0, hidden: 605, matching: 0,
  });
  assert.equal(rows.length, 605);
  assert.equal(counts(rows).matching, 605);
});

function sourceLocation(href) {
  return {
    querySelector(selector) {
      assert.equal(selector, '.position .location');
      return href === undefined ? null : {
        getAttribute(attribute) {
          assert.equal(attribute, 'href');
          return href;
        },
      };
    },
  };
}

test('a shareable location without a link keeps the same safe file selection', () => {
  const linked = sourceLocation('/blob/revision/app/shared.py#L4');
  const shareable = sourceLocation(null);
  const key = fileExclusionKey(shareable, 'app/shared.py');
  assert.equal(key, 'file:path:app/shared.py');
  assert.equal(fileExclusionKey(linked, 'app/shared.py'), key);
  const rows = [{ filtered: false, exclusionKeys: [key] }];
  assert.equal(counts(rows, [key]).matching, 0);
});

test('redacted files and ambiguous linkless names cannot be selected by file', () => {
  assert.equal(fileExclusionKey(sourceLocation(), 'Redacted locations'), null);

  const shareable = sourceLocation(null);
  const ambiguousName = 'app/example\\u202e.py';
  assert.equal(fileExclusionKey(shareable, ambiguousName), null);

  const linked = sourceLocation('/blob/revision/app/example%E2%80%AE.py#L4');
  assert.equal(fileExclusionKey(linked, ambiguousName), 'file:url:/blob/revision/app/example%E2%80%AE.py');
});
