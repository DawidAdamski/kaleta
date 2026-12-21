// SPDX-License-Identifier: AGPL-3.0-or-later
import { expect, test } from 'vitest';
import { createMemoryHistory } from 'vue-router';
import { portedPaths } from '../src/generated/shared';
import { createAppRouter, isPorted } from '../src/router';
import { screens } from '../src/screens';
import EmptyScreen from '../src/shell/EmptyScreen.vue';
import { isActive } from '../src/shell/navigation';

test('every ported path has a screen, and every screen a ported path', () => {
  expect(Object.keys(screens).toSorted()).toEqual([...portedPaths].toSorted());
});

test('a parameter written as the server writes it matches', () => {
  const screen = { titleKey: 'nav.tags', load: () => Promise.resolve(EmptyScreen) } as const;
  const router = createAppRouter({ '/funds/{fund_id}': screen }, createMemoryHistory());
  expect(router.resolve('/funds/12').params).toEqual({ fund_id: '12' });
  expect(isPorted(router, '/funds/12')).toBe(true);
  expect(isPorted(router, '/funds')).toBe(false);
});

test('a page is active on its sub-pages, except the dashboard and the wizard', () => {
  expect(isActive('/reports', '/reports/money-flow')).toBe(true);
  expect(isActive('/wizard', '/wizard/gifts')).toBe(false);
  expect(isActive('/', '/tags')).toBe(false);
});
