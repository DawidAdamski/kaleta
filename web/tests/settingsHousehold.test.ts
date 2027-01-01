// SPDX-License-Identifier: AGPL-3.0-or-later
import { expect, test } from 'vitest';
import { dayText, momentText } from '../src/screens/settings/household/householdText';

test('a day is written as the browser sees it, and none as a dash', () => {
  const local = new Date(2027, 0, 5, 14, 30);
  expect(dayText(local.toISOString())).toBe('2027-01-05');
  expect(dayText(null)).toBe('—');
});

test('when a link stops working is written to the minute', () => {
  const local = new Date(2027, 0, 5, 9, 7);
  expect(momentText(local.toISOString())).toBe('2027-01-05 09:07');
});
