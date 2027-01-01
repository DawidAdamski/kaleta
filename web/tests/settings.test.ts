// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { createMemoryHistory } from 'vue-router';
import { settingsTabs } from '../src/generated/shared';
import { loadLanguage } from '../src/i18n';
import { createAppRouter } from '../src/router';
import { screens } from '../src/screens';
import { panels } from '../src/screens/settings/panels';
import { settingsTabHref, settingsTabName } from '../src/screens/settings/settingsTabs';
import { mockFetch } from './support';

beforeEach(async () => {
  await loadLanguage('en');
});

test('every tab the server names has a panel', () => {
  const names = settingsTabs.map((entry) => entry.name);
  expect(Object.keys(panels).toSorted()).toEqual(names.toSorted());
});

test('all eleven tabs stand in the order of the old page', () => {
  expect(settingsTabs.map((entry) => entry.name)).toEqual([
    'general',
    'appearance',
    'features',
    'notifications',
    'privacy',
    'import',
    'data',
    'security',
    'household',
    'history',
    'about',
  ]);
});

test("an unknown name opens the first tab; every tab is the SPA's", () => {
  expect(settingsTabName('nonsense')).toBe('general');
  expect(settingsTabName(undefined)).toBe('general');
  expect(settingsTabHref('general')).toBe('/settings/general');
  expect(settingsTabHref('security')).toBe('/settings/security');
  expect(settingsTabHref('household')).toBe('/settings/household');
});

async function open(path: string) {
  const router = createAppRouter(screens, createMemoryHistory());
  await router.push(path);
  const App = { template: '<router-view />' };
  const page = mount(App, {
    attachTo: document.body,
    global: { plugins: [router, Quasar] },
  });
  await flushPromises();
  return { page, router };
}

test('every tab links to its page in the SPA', async () => {
  const { page } = await open('/settings/general');
  const links = [...document.querySelectorAll<HTMLAnchorElement>('.k-tabs a')];
  expect(links).toHaveLength(11);
  const security = links.find((link) => link.textContent?.includes('Security'));
  expect(security?.getAttribute('href')).toBe('/settings/security');
  const household = links.find((link) => link.textContent?.includes('Household'));
  expect(household?.getAttribute('href')).toBe('/settings/household');
  page.unmount();
});

test('a bare /settings opens the first tab', async () => {
  const { page, router } = await open('/settings');
  expect(router.currentRoute.value.path).toBe('/settings/general');
  page.unmount();
});

test('an unknown tab in the address becomes the first', async () => {
  const { page, router } = await open('/settings/nonsense');
  expect(router.currentRoute.value.path).toBe('/settings/general');
  page.unmount();
});

test('the Security and Household tabs stay in the SPA', async () => {
  const assign = vi.fn();
  vi.stubGlobal('location', { ...window.location, assign });
  // The panels' own reads stay unanswered: this is about the route, not their content.
  const pending = new Promise<Response>(() => undefined);
  mockFetch({
    '/api/v1/household': pending,
    '/api/v1/account/deletion': pending,
    '/api/v1/auth/mfa': pending,
    '/api/v1/session/keys': pending,
    '/api/v1/auth/tokens': pending,
  });
  for (const tab of ['security', 'household']) {
    const { page, router } = await open(`/settings/${tab}`);
    expect(router.currentRoute.value.path).toBe(`/settings/${tab}`);
    await vi.waitFor(() =>
      expect(document.querySelector(`[data-testid="${tab}-panel"]`)).not.toBeNull(),
    );
    page.unmount();
  }
  expect(assign).not.toHaveBeenCalled();
  vi.unstubAllGlobals();
});
