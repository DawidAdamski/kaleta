// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { connectApi } from '../src/api/client';
import type { ChartColours } from '../src/components/charts';
import { loadLanguage, t } from '../src/i18n';
import { reportFailure } from '../src/report';
import MoneyFlowScreen from '../src/screens/reports/MoneyFlowScreen.vue';
import PeriodControls from '../src/screens/reports/PeriodControls.vue';
import ReportChart from '../src/screens/reports/ReportChart.vue';
import SpendingByCategoryScreen from '../src/screens/reports/SpendingByCategoryScreen.vue';
import TopMerchantsScreen from '../src/screens/reports/TopMerchantsScreen.vue';
import { useSessionStore } from '../src/stores/session';
import { mockFetch, session } from './support';

const PERIOD = '/api/v1/reports/period';
const FLOW = '/api/v1/reports/money-flow';
const SPENDING = '/api/v1/reports/spending-by-category';
const MERCHANTS = '/api/v1/reports/top-merchants';
const period = { year: 2026, month: 7, start: '2026-07-01', end: '2026-07-18', years: [2026] };
const flow = {
  nodes: [
    { id: 'in:1', label: 'Pensja', kind: 'source' },
    { id: 'pool', label: 'Budget', kind: 'pool' },
    { id: 'out:2', label: 'Czynsz', kind: 'sink' },
    { id: 'out:loans', label: 'Loans', kind: 'sink' },
    { id: 'surplus', label: 'Surplus', kind: 'surplus' },
  ],
  links: [
    { source: 'in:1', target: 'pool', amount: '6000.00' },
    { source: 'pool', target: 'out:2', amount: '2500.00' },
    { source: 'pool', target: 'out:loans', amount: '400.00' },
    { source: 'pool', target: 'surplus', amount: '3100.00' },
  ],
  total_in: '6000.00',
  total_out: '2500.00',
  net: '3500.00',
  total_transfers: '0',
  period_label: '2026-07',
  mode: 'budget',
  outcome: 'surplus',
  outcome_amount: '3500.00',
  loans: [{ direction: 'out', amount: '400.00' }],
};

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/reports/money-flow',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  document.body.innerHTML = '';
  await loadLanguage('en');
});

/** What `fetch` was asked for, with the query: `mockFetch` keeps only the path. */
function addresses(): string[] {
  const asked: string[] = [];
  const answer = globalThis.fetch;
  vi.stubGlobal('fetch', (input: Request) => {
    asked.push(new URL(input.url).pathname + new URL(input.url).search);
    return answer(input);
  });
  return asked;
}

async function open(component: Parameters<typeof mount>[0]) {
  const pinia = createPinia();
  setActivePinia(pinia);
  useSessionStore().replace(session({ currency: 'EUR' }));
  const wrapper = mount(component, {
    attachTo: document.body,
    global: { plugins: [pinia, [Quasar, { plugins: { Notify } }]], stubs: { EChart: true } },
  });
  await flushPromises();
  return wrapper;
}

function figures(page: Awaited<ReturnType<typeof open>>): string[] {
  return page.findAll('[data-report-figure]').map((figure) => figure.text());
}

function download(page: Awaited<ReturnType<typeof open>>): {
  name: string | undefined;
  text: string;
} {
  const link = page.get('a[download]');
  const href = link.attributes('href') ?? '';
  return {
    name: link.attributes('download'),
    text: decodeURIComponent(href.split(',').slice(1).join(',')),
  };
}

test('money flow opens on this month and shows the loan money beside the net', async () => {
  mockFetch({ [PERIOD]: Response.json(period), [FLOW]: Response.json(flow) });
  const asked = addresses();
  const page = await open(MoneyFlowScreen);

  expect(asked).toEqual([PERIOD, `${FLOW}?year=2026&month=7&mode=budget&depth=1&top_n=12`]);
  expect(figures(page)).toEqual(['6,000.00 EUR', '2,500.00 EUR', '3,500.00 EUR', '400.00 EUR']);
  expect(page.text()).toContain(t('money_flow.surplus'));
  expect(page.text()).toContain(t('reports_lib.loans_out'));
  expect(page.text()).not.toContain(t('money_flow.transfers'));
  expect(download(page)).toEqual({
    name: 'money_flow_2026-07.csv',
    text:
      '\uFEFFsource,target,amount\n' +
      'Pensja,Budget,6000.00\n' +
      'Budget,Czynsz,2500.00\n' +
      'Budget,Loans,400.00\n' +
      'Budget,Surplus,3100.00\n',
  });
});

test('a year, a range and the accounts view are asked for as the member picks them', async () => {
  const accounts = {
    ...flow,
    mode: 'accounts',
    total_transfers: '300.00',
    outcome: 'deficit',
    outcome_amount: '120.00',
    loans: [],
    period_label: '2026-07-01 – 2026-07-12',
  };
  mockFetch({ [PERIOD]: Response.json(period), [FLOW]: Response.json(accounts) });
  const asked = addresses();
  const page = await open(MoneyFlowScreen);
  const controls = page.findComponent(PeriodControls);

  controls.vm.$emit('update:modelValue', { kind: 'year', year: 2025 });
  await flushPromises();
  controls.vm.$emit('update:modelValue', { kind: 'range', start: '2026-07-01', end: '2026-07-12' });
  await flushPromises();
  const selects = page.findAllComponents({ name: 'QSelect' });
  const [view, depth, top] = selects.slice(-3);
  view?.vm.$emit('update:modelValue', 'accounts');
  depth?.vm.$emit('update:modelValue', 2);
  top?.vm.$emit('update:modelValue', 0);
  await flushPromises();

  expect(asked.slice(2)).toEqual([
    `${FLOW}?year=2025&mode=budget&depth=1&top_n=12`,
    `${FLOW}?start=2026-07-01&last=2026-07-12&mode=budget&depth=1&top_n=12`,
    `${FLOW}?start=2026-07-01&last=2026-07-12&mode=accounts&depth=2&top_n=0`,
  ]);
  expect(page.text()).toContain(t('money_flow.deficit'));
  expect(page.text()).toContain(t('money_flow.transfers'));
  expect(figures(page)).toContain('300.00 EUR');
  expect(download(page).name).toBe('money_flow_2026-07-01_–_2026-07-12.csv');
});

test('spending by category asks for both days and shows each share to one place', async () => {
  mockFetch({
    [PERIOD]: Response.json(period),
    [SPENDING]: Response.json({
      start: '2026-07-01',
      end: '2026-07-19',
      last: '2026-07-18',
      rows: [
        { category: 'Czynsz', amount: '300.00', share_pct: '66.6666666' },
        { category: 'Kino', amount: '150.00', share_pct: '33.3333333' },
      ],
      total: '450.00',
    }),
  });
  const asked = addresses();
  const page = await open(SpendingByCategoryScreen);

  expect(asked).toEqual([PERIOD, `${SPENDING}?start=2026-07-01&last=2026-07-18`]);
  const cells = page.findAll('tbody tr').map((row) => row.findAll('td').map((td) => td.text()));
  expect(cells).toEqual([
    ['Czynsz', '300.00 EUR', '66.7%'],
    ['Kino', '150.00 EUR', '33.3%'],
  ]);
  expect(download(page)).toEqual({
    name: 'spending_by_category_2026-07-01_2026-07-18.csv',
    text: '\uFEFFCategory,Amount,share_pct\nCzynsz,300.00,66.7\nKino,150.00,33.3\n',
  });
});

test('the spending donut keeps its legend in one row under the ring', async () => {
  mockFetch({
    [PERIOD]: Response.json(period),
    [SPENDING]: Response.json({
      start: '2026-07-01',
      end: '2026-07-19',
      last: '2026-07-18',
      rows: [{ category: 'Czynsz', amount: '300.00', share_pct: '100.00' }],
      total: '300.00',
    }),
  });
  const page = await open(SpendingByCategoryScreen);

  // A legend column beside the ring overlapped it on a phone.
  const build = page.findComponent(ReportChart).props('build') as (
    colours: ChartColours,
  ) => Record<string, unknown>;
  const colours = new Proxy({}, { get: () => '#000000' }) as ChartColours;
  const option = build(colours);
  expect(option.legend).toMatchObject({ orient: 'horizontal', left: 'center', bottom: 0 });
  const [donut] = option.series as { center?: unknown }[];
  expect(donut?.center).toEqual(['50%', '45%']);
});

test('top merchants asks for twenty payees and says who is left out', async () => {
  mockFetch({
    [PERIOD]: Response.json(period),
    [MERCHANTS]: Response.json([{ name: 'Sklep Ola', amount: '1280.00', count: 1204 }]),
  });
  const asked = addresses();
  const page = await open(TopMerchantsScreen);

  expect(asked).toEqual([PERIOD, `${MERCHANTS}?start=2026-07-01&last=2026-07-18&limit=20`]);
  const cells = page.findAll('tbody tr').map((row) => row.findAll('td').map((td) => td.text()));
  expect(cells).toEqual([['Sklep Ola', '1,280.00 EUR', '1 204']]);
  expect(page.text()).toContain(t('reports_lib.top_merchants_note'));
  expect(download(page)).toEqual({
    name: 'top_merchants.csv',
    text: '\uFEFFPayee,Amount,Transactions\nSklep Ola,1280.00,1204\n',
  });
});

test('a range with nothing in it shows the empty state', async () => {
  mockFetch({ [PERIOD]: Response.json(period), [MERCHANTS]: Response.json([]) });
  const page = await open(TopMerchantsScreen);
  expect(page.text()).toContain(t('reports_lib.empty_title'));
  expect(page.find('a[download]').exists()).toBe(false);
});
