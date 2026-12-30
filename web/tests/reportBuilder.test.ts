// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { connectApi } from '../src/api/client';
import type { ChartColours } from '../src/components/charts';
import { loadLanguage, t } from '../src/i18n';
import { reportFailure } from '../src/report';
import { builderChartOption } from '../src/screens/reports/builder/builderChart';
import {
  barWidths,
  changePctText,
  coveredText,
  labelText,
  NEW_QUERY,
  rampColour,
  topNText,
  typesText,
} from '../src/screens/reports/builder/builderText';
import ReportBuilderScreen from '../src/screens/reports/builder/ReportBuilderScreen.vue';
import { bodyOf, mockFetch, refusal, session } from './support';

const OPTIONS = '/api/v1/reports/builder/options';
const SAVED = '/api/v1/reports/saved';

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/reports/builder',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('en');
});

const colours: ChartColours = {
  ink: '#1C1A15',
  muted: '#6B6353',
  accent: '#9A4E1F',
  accentLight: '#DE7B45',
  accentText: '#9A4E1F',
  band: '#F3EFE7',
  hairline: '#EDE7DA',
  surface: '#FCFAF6',
  border: '#E2DBCC',
  neutralBar: '#D6C6B2',
  income: '#36684D',
  expense: '#B4472E',
  incomeInk: '#2B5440',
  expenseInk: '#8E3522',
  warm: '#9A4E1F',
};

const options = {
  charts: ['bar', 'line', 'pie', 'donut', 'table'].map((chart_type) => ({
    chart_type,
    available: true,
    reason_key: null,
  })),
  columns: ['share', 'rank', 'change', 'moving_avg'].map((column) => ({
    column,
    available: true,
    reason_key: null,
  })),
  active_columns: [],
  top_n_applies: true,
  has_total: true,
};

test('a moving average is a dashed line in the hue of its series', () => {
  const months = ['2025-01', '2025-02', '2025-03'].map((value, index) => ({
    label: { kind: 'text' as const, value },
    value: ['300.00', '600.00', '900.00'][index] ?? '0.00',
    share: 0,
    moving_avg: index === 2 ? '600.00' : null,
  }));
  const option = builderChartOption(
    { shape: 'rows', rows: months, total: '1800.00' },
    'line',
    3,
    colours,
  );
  const series = option.series as { lineStyle: { type: string; color: string }; data: unknown }[];
  expect(series.map((each) => each.lineStyle.type)).toEqual(['solid', 'dashed']);
  expect(series[1]?.lineStyle.color).toBe(series[0]?.lineStyle.color);
  // A window not yet full is a gap, not a zero.
  expect(series[1]?.data).toEqual([null, null, 600]);
});

test('with a second dimension the bars stack, a segment per series value', () => {
  const option = builderChartOption(
    {
      shape: 'pivot',
      series: [
        { kind: 'text', value: '2025-01' },
        { kind: 'text', value: '2025-02' },
      ],
      rows: [
        {
          label: { kind: 'category', value: 'Czynsz' },
          cells: [{ value: '9000.00' }, { value: '7000.00' }],
          total: '16000.00',
        },
      ],
      series_totals: ['9000.00', '7000.00'],
      grand_total: '16000.00',
    },
    'bar',
    3,
    colours,
  );
  const series = option.series as { type: string; stack: string; name: string; data: unknown }[];
  expect(series.map((each) => [each.type, each.stack, each.name, each.data])).toEqual([
    ['bar', 'total', '2025-01', [9000]],
    ['bar', 'total', '2025-02', [7000]],
  ]);
});

test('labels are said in the member language, names as they are', async () => {
  await loadLanguage('pl');
  expect(labelText({ kind: 'uncategorised', value: '' })).toBe('Bez kategorii');
  expect(labelText({ kind: 'no_institution', value: '' })).toBe(t('reports.no_institution'));
  expect(labelText({ kind: 'other', value: '' })).toBe('Pozostałe');
  expect(labelText({ kind: 'weekday', value: '1' })).toBe('Poniedziałek');
  expect(labelText({ kind: 'weekday', value: '0' })).toBe(t('payment_calendar.wd_full_sun'));
  expect(labelText({ kind: 'type', value: 'expense' })).toBe('Wydatek');
  expect(labelText({ kind: 'category', value: 'Jedzenie' })).toBe('Jedzenie');
  expect(labelText({ kind: 'text', value: '2025-01' })).toBe('2025-01');
});

test('a run names the months it covered', async () => {
  expect(coveredText('2026-01-01', '2026-09-30')).toBe('January – September 2026');
  expect(coveredText('2025-11-01', '2026-02-28')).toBe('November 2025 – February 2026');
  expect(coveredText('2026-09-01', '2026-09-30')).toBe('September 2026');
  expect(coveredText(null, null)).toBe('all time');
  await loadLanguage('pl');
  expect(coveredText('2026-01-01', '2026-09-30')).toBe('styczeń – wrzesień 2026');
});

test('the sentence words of types, limits and changes', () => {
  expect(typesText(['expense'])).toBe('expenses');
  expect(typesText(['income', 'expense'])).toBe('expenses + income');
  expect(typesText(['expense', 'income', 'transfer'])).toBe('all types');
  expect(topNText(10, true)).toBe('10');
  expect(topNText(0, true)).toBe('no limit');
  expect(topNText(10, false)).toBe('all periods');
  expect(changePctText(-22.2)).toBe('-22%');
  expect(changePctText(null)).toBe('—');
});

test('bars are as long as their share of the longest, shaded darkest first', () => {
  expect(barWidths(['900.00', '-450.00', '0.00'])).toEqual([100, 50, 0]);
  expect(barWidths(['0.00'])).toEqual([0]);
  // Ten bars shaded as artboard 3e shades them.
  expect(Array.from({ length: 10 }, (_, rank) => rampColour(rank, 10))).toEqual(
    [1, 2, 3, 3, 4, 4, 5, 5, 6, 6].map((step) => `var(--k-ramp-${step})`),
  );
  expect(rampColour(0, 1)).toBe('var(--k-ramp-1)');
});

async function open(answers: Parameters<typeof mockFetch>[0]) {
  const sent = mockFetch({
    [SAVED]: Response.json([]),
    '/api/v1/accounts/': Response.json([]),
    '/api/v1/categories/options': Response.json([]),
    '/api/v1/transactions/': Response.json({ items: [], total: 0, page: 1, page_size: 1 }),
    ...answers,
  });
  mount(ReportBuilderScreen, {
    attachTo: document.body,
    global: { plugins: [createPinia(), [Quasar, { plugins: { Notify } }]] },
  });
  await flushPromises();
  return sent;
}

test('a refused part of the query is said under the sentence, not in a toast', async () => {
  await open({
    [OPTIONS]: [
      Response.json({ config: NEW_QUERY, options }),
      refusal(422, 'validation_error', {
        message_key: 'reports.err_types_required',
        field: 'transaction_types',
      }),
    ],
  });
  // After mounting: Quasar puts `create` on Notify then.
  const notify = vi.spyOn(Notify, 'create');
  const types = document.querySelector<HTMLElement>('[data-slot="types"]');
  types?.click();
  await flushPromises();
  const expense = [...document.querySelectorAll<HTMLElement>('.q-menu .q-item')].find((item) =>
    item.textContent?.includes('Expense'),
  );
  expense?.click();
  await flushPromises();

  expect(document.querySelector('[role="alert"]')?.textContent).toContain(
    t('reports.err_types_required'),
  );
  expect(types?.getAttribute('aria-invalid')).toBe('true');
  // The query is the one the API last accepted.
  expect(types?.textContent).toContain('expenses');
  expect(notify).not.toHaveBeenCalled();
});

test('a double click on a saved report deletes it once', async () => {
  const report = { id: 4, name: 'Wydatki według konta', config: NEW_QUERY };
  const sent = await open({
    [OPTIONS]: Response.json({ config: NEW_QUERY, options }),
    [SAVED]: Response.json([report]),
    [`${SAVED}/4`]: new Response(null, { status: 204 }),
  });
  const button = document.querySelector<HTMLElement>('.k-rail-saved button[aria-label="Delete"]');
  button?.click();
  button?.click();
  await flushPromises();
  expect(sent.filter((request) => request.method === 'DELETE')).toHaveLength(1);
});

test('an edit sends the whole query being edited', async () => {
  const sent = await open({ [OPTIONS]: Response.json({ config: NEW_QUERY, options }) });
  document.querySelector<HTMLElement>('[data-rail-row="dimension:month"]')?.click();
  await flushPromises();
  const last = sent.filter((request) => request.path === OPTIONS).at(-1);
  if (last === undefined) throw new Error('No query was sent');
  expect(JSON.parse(await bodyOf(last))).toMatchObject({
    ...NEW_QUERY,
    dimension: 'month',
  });
});
