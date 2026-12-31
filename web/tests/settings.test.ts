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

beforeEach(async () => {
  await loadLanguage('en');
});

test('the tabs with a panel are the ones the server calls ported', () => {
  const ported = settingsTabs.filter((entry) => entry.ported).map((entry) => entry.name);
  expect(Object.keys(panels).toSorted()).toEqual(ported.toSorted());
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

test('an unknown name opens the first tab; an unported one lives on NiceGUI', () => {
  expect(settingsTabName('nonsense')).toBe('general');
  expect(settingsTabName(undefined)).toBe('general');
  expect(settingsTabHref('general')).toBe('/settings/general');
  expect(settingsTabHref('security')).toBe('/settings?tab=security');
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

test('a tab not ported yet is an ordinary link to the old page', async () => {
  const { page } = await open('/settings/general');
  const links = [...document.querySelectorAll<HTMLAnchorElement>('.k-tabs a')];
  expect(links).toHaveLength(11);
  const security = links.find((link) => link.textContent?.includes('Security'));
  expect(security?.getAttribute('href')).toBe('/settings?tab=security');
  const general = links.find((link) => link.textContent?.includes('General'));
  expect(general?.getAttribute('href')).toBe('/settings/general');
  page.unmount();
});

test('an unknown tab in the address becomes the first', async () => {
  const { page, router } = await open('/settings/nonsense');
  expect(router.currentRoute.value.path).toBe('/settings/general');
  page.unmount();
});

test('an address of a tab the SPA does not show leaves for the old page', async () => {
  const assign = vi.fn();
  vi.stubGlobal('location', { ...window.location, assign });
  const { page } = await open('/settings/security');
  expect(assign).toHaveBeenCalledWith('/settings?tab=security');
  page.unmount();
  vi.unstubAllGlobals();
});
