// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { connectApi } from '../src/api/client';
import type { ChartColours, ChartOption } from '../src/components/charts';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import {
  monthCode,
  rateCell,
  rateFigure,
  rateText,
  shortMonth,
} from '../src/screens/reports/rates';
import ReportChart from '../src/screens/reports/ReportChart.vue';
import SavingsRateScreen from '../src/screens/reports/SavingsRateScreen.vue';
import YearOverYearScreen from '../src/screens/reports/YearOverYearScreen.vue';
import YtdSummaryScreen from '../src/screens/reports/YtdSummaryScreen.vue';
import { useSessionStore } from '../src/stores/session';
import { mockFetch, session } from './support';

const PERIOD = '/api/v1/reports/period';
const period = {
  year: 2026,
  month: 5,
  start: '2026-05-01',
  end: '2026-05-06',
  years: [2025, 2026],
};
const zeros = (month: number) => ({
  month,
  this_year: '0.00',
  last_year: '0.00',
  delta: '0.00',
  delta_pct: null,
});
/** May 2026: this year so far against the same months of 2025, on income. */
const comparison = {
  year: 2026,
  basis: 'income',
  rows: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12].map(zeros),
  total_this_year: '900.00',
  total_last_year: '5000.00',
  total_delta: '-4100.00',
  months_compared: 5,
  this_year_to_date: '900.00',
  last_year_same_months: '1000.00',
  delta_to_date: '-100.00',
  favourable: false,
  empty: false,
};

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/reports/yoy',
  leave: vi.fn(),
  reload: vi.fn(),
});

async function open(component: Parameters<typeof mount>[0]) {
  const pinia = createPinia();
  setActivePinia(pinia);
  useSessionStore().replace(session({ currency: 'PLN' }));
  const wrapper = mount(component, {
    attachTo: document.body,
    global: {
      plugins: [pinia, [Quasar, { plugins: { Notify } }]],
      stubs: { EChart: true },
    },
  });
  await flushPromises();
  return wrapper;
}

beforeEach(async () => {
  await loadLanguage('en');
});

test('a rate is rounded for reading, and a month without income has none', () => {
  expect(rateText('33.33333333333333333333333333')).toBe('33.3%');
  expect(rateText('-1.75')).toBe('-1.8%');
  expect(rateText('1234.5')).toBe('1234.5%');
  expect(rateText(null)).toBe('—');
});

test('a CSV file leaves a missing rate empty instead of writing 0', () => {
  expect(rateCell('25')).toBe('25.0%');
  expect(rateCell(null)).toBe('');
  expect(rateFigure('55')).toBe('55.00');
  expect(rateFigure(undefined)).toBe('');
});

test('months are named from the translations', async () => {
  expect(shortMonth(7)).toBe('Jul');
  expect(monthCode(2025, 7)).toBe('2025-07');
  await loadLanguage('pl');
  expect(shortMonth(7)).not.toBe('Jul');
});

test('a year in progress is compared with the same months, and less income reads as bad', async () => {
  mockFetch({ [PERIOD]: Response.json(period), '/api/v1/reports/yoy': Response.json(comparison) });
  const page = await open(YearOverYearScreen);

  const figures = page.findAll('[data-report-figure]').map((figure) => figure.text());
  expect(figures).toEqual(['900.00 PLN', '1,000.00 PLN', '-100.00 PLN']);
  expect(page.text()).toContain(
    'Both years compared over January–May; May 2026 is not over yet. All of 2025: 5,000.00 PLN.',
  );
  expect(page.findAll('.q-icon.k-amount--out')).toHaveLength(1);
});

test('the year-to-date CSV keeps a missing savings rate empty', async () => {
  const summary = {
    year: 2026,
    income: '0.00',
    expenses: '120.00',
    net: '-120.00',
    savings_rate_pct: null,
    top_expense_categories: [{ category: 'Czynsz', amount: '120.00', share_pct: '100' }],
    start: '2026-01-01',
    end: '2026-05-06',
    empty: false,
  };
  mockFetch({ [PERIOD]: Response.json(period), '/api/v1/reports/ytd': Response.json(summary) });
  const page = await open(YtdSummaryScreen);

  expect(page.text()).toContain('From 01.01.2026 to 06.05.2026.');
  const href = page.get('a[download]').attributes('href') ?? '';
  expect(decodeURIComponent(href.split(',').slice(1).join(','))).toContain('savings_rate_pct,,\n');
});

test('the savings rate draws its target inside the series, where ECharts shows it', async () => {
  const month = (number: number, rate: string | null) => ({
    year: 2026,
    month: number,
    income: '1000.00',
    expenses: '800.00',
    savings: '200.00',
    rate_pct: rate,
    meets_target: rate !== null,
    in_progress: number === 5,
  });
  const rates = {
    months: [month(4, null), month(5, '20')],
    target_pct: '20',
    average_pct: '10',
    empty: false,
  };
  mockFetch({ '/api/v1/reports/savings-rate': Response.json(rates) });
  const page = await open(SavingsRateScreen);

  const build = page.findComponent(ReportChart).props('build') as (
    colours: ChartColours,
  ) => ChartOption;
  const colours = new Proxy({}, { get: () => '#000000' }) as ChartColours;
  const [line] = build(colours).series as { markLine?: { data?: unknown }; data?: unknown }[];
  expect(line?.markLine?.data).toEqual([{ yAxis: 20 }]);
  expect(line?.data).toEqual([null, 20]);
  expect(page.text()).toContain('The average counts a month without income as 0%.');
});
