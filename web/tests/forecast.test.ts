// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { connectApi } from '../src/api/client';
import { loadLanguage, t } from '../src/i18n';
import { reportFailure } from '../src/report';
import ForecastScreen from '../src/screens/forecast/ForecastScreen.vue';
import { bodyOf, mockFetch, refusal, session } from './support';

const SETTINGS = '/api/v1/forecast/settings';
const VIEW = '/api/v1/forecast/view';
const settings = {
  accounts: [{ id: 3, name: 'Konto osobiste' }],
  horizons: [30, 60, 90],
  forecaster_model: 'naive',
  settings: { account_id: 3, horizon_days: 90, preset: 'baseline', scenarios: [] },
};

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/forecast',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('pl');
});

async function open(answers: Parameters<typeof mockFetch>[0]) {
  const sent = mockFetch(answers);
  mount(ForecastScreen, {
    attachTo: document.body,
    global: { plugins: [createPinia(), [Quasar, { plugins: { Notify } }]] },
  });
  await flushPromises();
  return sent;
}

test('a model that gave no answer is said on the page, not in a toast', async () => {
  let answer: (response: Response) => void = () => undefined;
  const later = new Promise<Response>((resolve) => (answer = resolve));
  const sent = await open({ [SETTINGS]: Response.json(settings), [VIEW]: later });
  const notify = vi.spyOn(Notify, 'create');
  answer(refusal(503, 'forecast_unavailable', { message_key: 'forecast.unavailable' }));
  await flushPromises();

  const view = sent.find((request) => request.path === VIEW);
  if (view === undefined) throw new Error('The forecast was not asked for');
  // The remembered account and horizon are the ones asked for.
  expect(JSON.parse(await bodyOf(view))).toMatchObject({ account_id: 3, horizon_days: 90 });
  expect(document.querySelector('[role="alert"]')?.textContent).toContain(
    t('forecast.unavailable'),
  );
  expect(document.querySelector('[data-kpi]')).toBeNull();
  expect(notify).not.toHaveBeenCalled();
});

test('settings that do not load offer to try again', async () => {
  await open({ [SETTINGS]: refusal(500, 'error') });
  expect(document.body.textContent).toContain(t('common.try_again'));
});
