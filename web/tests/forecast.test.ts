// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { connectApi } from '../src/api/client';
import { loadLanguage, t } from '../src/i18n';
import { reportFailure } from '../src/report';
import ForecastScreen from '../src/screens/forecast/ForecastScreen.vue';
import { axisDays, valueAxis } from '../src/screens/forecast/forecastChart';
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
    global: {
      plugins: [createPinia(), [Quasar, { plugins: { Notify } }]],
      // A canvas is not drawn here; the chart has tests of its own in the browser.
      stubs: { EChart: true },
    },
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

const point = (date: string, value: string, isForecast: boolean) => ({
  date,
  value,
  lower: value,
  upper: value,
  spread: '0.00',
  is_forecast: isForecast,
});
const answered = {
  account_id: 3,
  account_name: 'Konto osobiste',
  horizon_days: 90,
  preset: 'baseline',
  forecaster_model: 'prophet',
  insufficient_data: false,
  history_days: 1,
  points: [point('2026-09-10', '100.00', false), point('2026-09-11', '110.00', true)],
  baseline: [],
  upcoming: [point('2026-09-11', '110.00', true)],
  kpis: {
    balance_today: '100.00',
    balance_date: '2026-09-10',
    predicted: '110.00',
    change: '10.00',
    confidence: '0.00',
    horizon_date: '2026-09-11',
  },
  planned: [],
  scenarios: [],
  default_scenario_date: '2026-09-11',
  today: '2026-09-10',
};

function eyebrow(): string {
  return document.querySelector('[data-page-eyebrow]')?.textContent ?? '';
}

function horizonButton(label: string): HTMLElement {
  const found = [...document.querySelectorAll<HTMLElement>('.k-segment button')].find(
    (b) => b.textContent.trim() === label,
  );
  if (found === undefined) throw new Error(`No button "${label}"`);
  return found;
}

test('with Prophet a change waits for Re-run and says so, until it is undone', async () => {
  const sent = await open({
    [SETTINGS]: Response.json({ ...settings, forecaster_model: 'prophet' }),
    [VIEW]: Response.json(answered),
  });
  const views = () => sent.filter((request) => request.path === VIEW).length;
  expect(views()).toBe(1);

  horizonButton(t('forecast.days_30')).click();
  await flushPromises();
  await new Promise((resolve) => setTimeout(resolve, 400));
  expect(eyebrow()).toBe(t('forecast.stale_hint'));
  expect(views()).toBe(1);

  horizonButton(t('forecast.days_90')).click();
  await flushPromises();
  expect(eyebrow()).not.toBe(t('forecast.stale_hint'));
  expect(views()).toBe(1);
});

test('the date axis names today and steps from it both ways', () => {
  // 92 days of history and a 60-day horizon, as artboard `3a` draws them.
  expect(axisDays('2026-06-10', '2026-09-10', '2026-11-09')).toEqual([
    '2026-06-12',
    '2026-07-12',
    '2026-08-11',
    '2026-09-10',
    '2026-10-10',
    '2026-11-09',
  ]);
});

test('the naive model has no Re-run: every change runs by itself', async () => {
  await open({ [SETTINGS]: Response.json(settings), [VIEW]: Response.json(answered) });
  expect(document.body.textContent).not.toContain(t('forecast.rerun'));
});

test('the chart asks for three months of history', async () => {
  const sent = await open({ [SETTINGS]: Response.json(settings), [VIEW]: Response.json(answered) });
  const view = sent.find((request) => request.path === VIEW);
  if (view === undefined) throw new Error('No view asked for');
  expect(JSON.parse(await bodyOf(view))).toMatchObject({ shown_history_days: 92 });
});

test('the balance axis fits the balance in round steps', () => {
  // A span of 14 600 in four steps of 3 650, rounded up to 5 000.
  expect(valueAxis(39_100, 53_700)).toEqual({ min: 35_000, max: 55_000, interval: 5_000 });
  expect(valueAxis(100, 100)).toEqual({ min: 90, max: 110, interval: 5 });
});
