// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * How the mapping step names columns and cuts sample cells. Ported from
 * `tests/unit/views/test_import_mapping_badges.py` of the NiceGUI page; the row
 * count's number format is `countText`'s, tested in `money.test.ts`.
 */
import { beforeEach, expect, test } from 'vitest';
import { loadLanguage, tPlural } from '../src/i18n';
import { countText } from '../src/money';
import { CELL_CHARS, columnLabel, sampleCell } from '../src/screens/import/columns';

beforeEach(async () => {
  await loadLanguage('en');
});

test('a short value is left alone, trimmed', () => {
  expect(sampleCell('  Biedronka  ')).toEqual({ whole: 'Biedronka', shown: 'Biedronka' });
});

test('a long value is cut with an ellipsis, and kept whole for the hover', () => {
  const cell = sampleCell('A'.repeat(60));
  expect(cell.shown).toHaveLength(CELL_CHARS);
  expect(cell.shown.endsWith('…')).toBe(true);
  expect(cell.whole).toBe('A'.repeat(60));
});

test('a missing cell is empty', () => {
  expect(sampleCell(undefined)).toEqual({ whole: '', shown: '' });
});

test('a named column is numbered and named', () => {
  expect(columnLabel(0, ' Data ')).toBe('1: Data');
});

test('a blank header still gets a name', () => {
  expect(columnLabel(2, '   ')).toBe('3: Column 3');
});

test('the row count reads in English with the app thousands separator', () => {
  expect(tPlural('import.rows_count', 1, { count: countText(1) })).toBe('1 row');
  expect(tPlural('import.rows_count', 1245, { count: countText(1245) })).toBe('1 245 rows');
});
