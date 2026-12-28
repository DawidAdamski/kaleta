// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { connectApi } from '../src/api/client';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import ScenariosScreen from '../src/screens/wizard/scenarios/ScenariosScreen.vue';
import { mockFetch, session } from './support';

const SIMULATION = '/api/v1/forecast/simulation';

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/wizard/scenarios',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('en');
});

function answer(before: string, after: string) {
  return Response.json({
    account_id: null,
    account_name: 'All accounts',
    horizon_months: 12,
    forecaster_model: 'naive',
    insufficient_data: false,
    points: [],
    baseline: [],
    scenarios: [],
    verdict: {
      monthly_delta: '0.00',
      balance_before: before,
      balance_after: after,
      first_negative_before: null,
      first_negative_after: null,
      runway_before: null,
      runway_after: null,
      outcome: 'stays_positive',
    },
    today: '2026-12-28',
  });
}

test('an answer a later question overtook is not shown', async () => {
  let first: (response: Response) => void = () => undefined;
  const slow = new Promise<Response>((resolve) => (first = resolve));
  mockFetch({
    '/api/v1/accounts/': Response.json([]),
    [SIMULATION]: [slow, answer('500.00', '500.00')],
  });
  const screen = mount(ScenariosScreen, {
    attachTo: document.body,
    global: {
      plugins: [createPinia(), [Quasar, { plugins: { Notify } }]],
      stubs: { EChart: true, AppLink: true },
    },
  });
  await flushPromises();
  // The horizon changes while the first run is still out.
  screen.findComponent({ name: 'QSelect' }).vm.$emit('update:modelValue', 0);
  await flushPromises();
  expect(document.querySelector('[data-verdict="balance"]')?.textContent).toContain('500.00');

  first(answer('900.00', '900.00'));
  await flushPromises();
  expect(document.querySelector('[data-verdict="balance"]')?.textContent).toContain('500.00');
  screen.unmount();
});
