// SPDX-License-Identifier: AGPL-3.0-or-later
import { beforeEach, expect, test } from 'vitest';
import { loadLanguage } from '../src/i18n';
import {
  dateText,
  dayMonth,
  figures,
  isNegative,
  percent,
  percentCard,
  whole,
} from '../src/screens/budgets/budgetText';

beforeEach(async () => {
  await loadLanguage('en');
});

test.each([
  ['1400.00', '1 400.00'],
  ['-212.30', '-212.30'],
  ['0', '0.00'],
  ['90071992547409931234.56', '90 071 992 547 409 931 234.56'],
])('a realization figure %s reads %s', (amount, shown) => {
  expect(figures(amount)).toBe(shown);
});

test('a realization figure takes the decimal comma in Polish', async () => {
  await loadLanguage('pl');
  expect(figures('1400.00')).toBe('1 400,00');
  expect(figures('-212.30')).toBe('-212,30');
});

test.each([
  ['17250.00', '17 250'],
  ['0.40', '0'],
  ['0.00', '—'],
  ['0', '—'],
  [null, '—'],
  [undefined, '—'],
])('a plan figure %s reads %s', (amount, shown) => {
  expect(whole(amount)).toBe(shown);
});

test('a percentage without a plan is infinite, and others are whole', () => {
  expect(percent(null)).toBe('∞');
  expect(percent(93.04)).toBe('93%');
});

test('the Used card gives the share one decimal', () => {
  expect(percentCard(null)).toBe('∞');
  expect(percentCard(93.04)).toBe('93.0%');
});

test('dates are written day first', async () => {
  expect(dayMonth('2026-09-01')).toBe('01.09');
  expect(dateText('2026-12-01')).toBe('01 Dec 2026');
  await loadLanguage('pl');
  expect(dateText('2026-12-31')).toMatch(/^31 gru 2026$/);
});

test('a short remainder is the one with a minus sign', () => {
  expect(isNegative('-0.01')).toBe(true);
  expect(isNegative('0.00')).toBe(false);
});
