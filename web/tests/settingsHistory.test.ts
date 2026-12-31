// SPDX-License-Identifier: AGPL-3.0-or-later
import { beforeEach, expect, test } from 'vitest';
import type { components } from '../src/generated/api';
import { loadLanguage } from '../src/i18n';
import {
  changesSummary,
  operationBadge,
  revertible,
} from '../src/screens/settings/history/historyText';
import { columnSummary } from '../src/screens/settings/import/columnSummary';

type Entry = components['schemas']['AuditEntryResponse'];

beforeEach(async () => {
  await loadLanguage('en');
});

function entry(overrides: Partial<Entry>): Entry {
  return {
    id: 1,
    timestamp: '2026-10-01T12:00:00Z',
    operation: 'UPDATE',
    table_name: 'payees',
    record_id: 7,
    reverted: false,
    changed_fields: [],
    member_name: null,
    ...overrides,
  };
}

test('an update lists six fields by name and counts the rest', () => {
  const fields = ['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h'];
  expect(changesSummary(entry({ changed_fields: fields }))).toBe('a, b, c, d, e, f +2');
  expect(changesSummary(entry({ changed_fields: ['name'] }))).toBe('name');
  expect(changesSummary(entry({ operation: 'INSERT' }))).toBe('new record');
  expect(changesSummary(entry({ operation: 'DELETE' }))).toBe('full record');
});

test('only a change not yet reverted can be reverted, never a sign-in', () => {
  expect(revertible(entry({}))).toBe(true);
  expect(revertible(entry({ reverted: true }))).toBe(false);
  expect(revertible(entry({ operation: 'AUTH', table_name: 'session' }))).toBe(false);
  expect(operationBadge('DELETE')).toEqual({ label: 'Deleted', color: 'negative' });
  expect(operationBadge('AUTH').label).toBe('Access');
});

test('a mapping says which column each role reads', () => {
  expect(columnSummary({ date: 0, amount: 3, encoding: 'utf-8', payee: '' })).toBe(
    'date:0, amount:3',
  );
  expect(columnSummary({})).toBe('—');
});
