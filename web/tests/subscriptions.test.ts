// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { createMemoryHistory } from 'vue-router';
import { connectApi } from '../src/api/client';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import { createAppRouter } from '../src/router';
import SubscriptionsScreen from '../src/screens/wizard/subscriptions/SubscriptionsScreen.vue';
import { useSessionStore } from '../src/stores/session';
import { bodyOf, mockFetch, refusal, session } from './support';

const PANEL = '/api/v1/subscriptions/panel';
const TREE = '/api/v1/subscriptions/category-tree';
const totals = { active_count: 0, monthly_total: '0.00', yearly_total: '0.00' };
const panel = (ready: boolean) => ({
  totals,
  current: [],
  cancelled: [],
  renewals: [],
  candidates: [],
  groups: [],
  root_name: null,
  categories: [],
  tree_ready: ready,
  window_days: 365,
});

connectApi({
  current: () => session({ language: 'pl' }),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/wizard/subscriptions',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('en');
});

async function open(answers: Parameters<typeof mockFetch>[0]) {
  const sent = mockFetch(answers);
  const pinia = createPinia();
  setActivePinia(pinia);
  useSessionStore().replace(session({ language: 'pl', subscriptions_detector_days: 365 }));
  const router = createAppRouter({}, createMemoryHistory());
  mount(SubscriptionsScreen, {
    attachTo: document.body,
    global: { plugins: [pinia, router, [Quasar, { plugins: { Notify } }]] },
  });
  await flushPromises();
  return sent;
}

test('a panel that did not load can be read again', async () => {
  await open({ [PANEL]: [refusal(500, 'internal_error'), Response.json(panel(true))] });
  expect(document.body.textContent).toContain('Try again');

  [...document.querySelectorAll('button')]
    .find((b) => b.textContent.includes('Try again'))
    ?.click();
  await flushPromises();
  expect(document.body.textContent).toContain('No subscriptions yet.');
});

test('a tree that is not ready is set up once, in the language of the session', async () => {
  const sent = await open({
    [PANEL]: [Response.json(panel(false)), Response.json(panel(false))],
    [TREE]: new Response(null, { status: 204 }),
  });

  const [setup, ...again] = sent.filter((one) => one.path === TREE);
  expect(again).toHaveLength(0);
  expect(setup && JSON.parse(await bodyOf(setup))).toEqual({ language: 'pl' });
  expect(sent.filter((one) => one.path === PANEL)).toHaveLength(2);
  expect(document.body.textContent).toContain('No subscriptions yet.');
});
