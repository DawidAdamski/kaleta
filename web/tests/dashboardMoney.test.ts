// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The dashboard's money widgets, each mounted alone: the harness they are shown on
 * until the dashboard page (lane W1) is there to hold them.
 */
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import type { Component } from 'vue';
import { connectApi } from '../src/api/client';
import { themeColours } from '../src/components/charts';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import { cashflowOption } from '../src/screens/dashboard/money/moneyCharts';
import { widgets, type WidgetId } from '../src/screens/dashboard/widgets';
import BalanceCard from '../src/screens/dashboard/widgets/BalanceCard.vue';
import CashflowChart from '../src/screens/dashboard/widgets/CashflowChart.vue';
import CreditUtilization from '../src/screens/dashboard/widgets/CreditUtilization.vue';
import MonthCard from '../src/screens/dashboard/widgets/MonthCard.vue';
import NetWorthTrend from '../src/screens/dashboard/widgets/NetWorthTrend.vue';
import SafeToSpend from '../src/screens/dashboard/widgets/SafeToSpend.vue';
import SavingsRateTrend from '../src/screens/dashboard/widgets/SavingsRateTrend.vue';
import YtdSummary from '../src/screens/dashboard/widgets/YtdSummary.vue';
import { useSessionStore } from '../src/stores/session';
import { mockFetch, refusal, session } from './support';

const D = '/api/v1/dashboard';

const balance = {
  total: '64648.01',
  delta: { absolute: '1000.00', percent: '31.75', reference_date: '2026-11-29', trend: 'up' },
  accounts: [
    { id: 1, name: 'Konto główne', balance: '50000.00' },
    { id: 2, name: 'Karta kredytowa', balance: '-4000.00' },
    { id: 3, name: 'Oszczędności', balance: '18000.00' },
  ],
  other_count: 2,
  other_total: '648.01',
};
const month = {
  year: 2026,
  month: 12,
  income: '5000.00',
  expenses: '4000.00',
  net: '1000.00',
  rate_pct: '20.0',
  fill_pct: '20.00',
  target_pct: '20',
  meets_target: true,
  net_worth: '120500.00',
};
const safeToSpend = {
  as_of: '2026-12-29',
  income: '6000.00',
  committed: '2200.00',
  spent: '1500.00',
  free: '2300.00',
  days_left: 3,
  per_day: '766.67',
  trailing_avg_per_day: '74.80',
  spendable: true,
  bar: {
    committed_pct: '36.6667',
    spent_pct: '25.0000',
    free_pct: '38.3333',
    free_shown: '2300.00',
  },
};
const cashflow = [11, 12].map((m) => ({
  year: 2026,
  month: m,
  income: '5000.00',
  expenses: '4000.00',
  net: '1000.00',
  label: `2026-${m}`,
}));

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/',
  leave: vi.fn(),
  reload: vi.fn(),
});

/** A phone's width (`true`) or a desktop's, as the widgets ask `matchMedia`. */
function width(narrow: boolean): void {
  vi.spyOn(window, 'matchMedia').mockImplementation(
    (query: string) =>
      ({
        matches: narrow,
        media: query,
        addEventListener: () => undefined,
        removeEventListener: () => undefined,
      }) as unknown as MediaQueryList,
  );
}

beforeEach(async () => {
  await loadLanguage('pl');
  width(false);
});

afterEach(() => {
  vi.restoreAllMocks();
});

async function show(widget: Component) {
  const pinia = createPinia();
  setActivePinia(pinia);
  useSessionStore().replace(session());
  const mounted = mount(widget, {
    props: { cols: 2, rows: 2 },
    attachTo: document.body,
    global: { plugins: [pinia, [Quasar, { plugins: { Notify } }]], stubs: { EChart: true } },
  });
  await flushPromises();
  return mounted;
}

test('the balance card writes the hero, its change and the tiles', async () => {
  mockFetch({ [`${D}/balance`]: Response.json(balance) });
  const card = await show(BalanceCard);
  expect(card.find('.k-dash-hero').text()).toBe('64,648.01');
  expect(card.find('.k-dash-hero__cents').text()).toBe('.01');
  const change = card.find('.balance-change');
  expect(change.text()).toBe('▲ +1,000.00 PLN (+31.75%)');
  expect(change.classes()).toContain('k-trend--pos');
  expect(card.find('.k-dash-trend .k-muted').text()).toBe('vs. 29 lis 2026');
  const tiles = card.findAll('.k-account-chip').map((tile) => tile.text());
  expect(tiles).toHaveLength(4);
  expect(tiles[1]).toContain('-4,000.00');
  expect(tiles[3]).toContain('Pozostałe konta (2)');
  expect(tiles[3]).toContain('648.01');
  card.unmount();
});

test('a fall reads as its arrow, and nothing to compare with as a dash', async () => {
  const fall = {
    absolute: '-250.00',
    percent: '-3.10',
    reference_date: '2026-11-29',
    trend: 'down',
  };
  mockFetch({ [`${D}/balance`]: [Response.json({ ...balance, delta: fall })] });
  const card = await show(BalanceCard);
  expect(card.find('.balance-change').text()).toBe('▼ 250.00 PLN (-3.10%)');
  expect(card.find('.balance-change').classes()).toContain('k-trend--neg');
  expect(card.find('.k-dash-trend .k-muted').text()).toBe('vs. 29 lis 2026');
  card.unmount();

  mockFetch({ [`${D}/balance`]: Response.json({ ...balance, delta: null, other_count: 0 }) });
  const none = await show(BalanceCard);
  expect(none.find('.k-dash-trend').text()).toBe('—');
  expect(none.findAll('.k-account-chip')).toHaveLength(3);
  none.unmount();
});

test('a widget that did not load says so, and loads again on asking', async () => {
  mockFetch({ [`${D}/balance`]: [refusal(500, 'server_error'), Response.json(balance)] });
  const card = await show(BalanceCard);
  expect(card.find('[role="alert"]').text()).toContain('Nie udało się tego wczytać.');
  await card.find('[role="alert"] button').trigger('click');
  await flushPromises();
  expect(card.find('.k-dash-hero').text()).toBe('64,648.01');
  card.unmount();
});

test('the month card shows its figures while the prediction is still coming', async () => {
  let answer: (response: Response) => void = () => undefined;
  const slow = new Promise<Response>((resolve) => {
    answer = resolve;
  });
  mockFetch({ [`${D}/month`]: Response.json(month), [`${D}/prediction`]: slow });
  const card = await show(MonthCard);
  const figures = card.findAll('.k-dash-figure').map((figure) => figure.text());
  expect(figures).toEqual(['5,000.00', '4,000.00', '+1,000.00']);
  expect(card.text()).toContain('Zostało 20.0% przychodu');
  expect(card.text()).toContain('Cel 20%');
  const fill = card.find('.k-pace__fill');
  expect(fill.attributes('style')).toContain('width: 20.00%');
  expect(fill.classes()).toContain('month-pace--met');
  expect(card.find('.k-pace__tick').attributes('style')).toContain('left: 20%');
  expect(card.find('[role="status"]').exists()).toBe(true);

  answer(Response.json({ as_of: '2026-12-29', balance_30d: '61200.50' }));
  await flushPromises();
  const footer = card.findAll('.k-dash-foot-figure').map((figure) => figure.text());
  expect(footer).toEqual(['61,200.50', '120,500.00']);
  card.unmount();
});

test('a month without income keeps nothing, and a forecast without an answer is a dash', async () => {
  mockFetch({
    [`${D}/month`]: Response.json({
      ...month,
      rate_pct: null,
      fill_pct: '0.00',
      meets_target: false,
    }),
    [`${D}/prediction`]: Response.json({ as_of: '2026-12-29', balance_30d: null }),
  });
  const card = await show(MonthCard);
  expect(card.text()).toContain('Brak przychodu w tym miesiącu');
  expect(card.find('.k-pace__fill').classes()).toContain('month-pace--short');
  expect(card.findAll('.k-dash-foot-figure')[0]?.text()).toBe('—');
  card.unmount();
});

test('on a phone the month card is the band of three figures, and asks no forecast', async () => {
  width(true);
  const sent = mockFetch({ [`${D}/month`]: Response.json(month) });
  const band = await show(MonthCard);
  expect(band.find('.q-card').exists()).toBe(false);
  expect(band.findAll('.k-dash-figure--band').map((f) => f.text())).toEqual([
    '5,000.00',
    '4,000.00',
    '+1,000.00',
  ]);
  expect(band.find('.k-pace').exists()).toBe(false);
  expect(sent.map((request) => request.path)).toEqual([`${D}/month`]);
  band.unmount();
});

test('safe to spend: the figure, the day, and a bar of three', async () => {
  mockFetch({ '/api/v1/reports/safe-to-spend': Response.json(safeToSpend) });
  const hero = await show(SafeToSpend);
  expect(hero.find('.k-eyebrow').text()).toBe('Można wydać · zostały 3 dni');
  expect(hero.find('.k-dash-hero').text()).toBe('2,300.00 PLN');
  expect(hero.find('.k-hero-rate').text()).toBe('766.67 PLN dziennie. Średnio wydajesz 74.80 PLN.');
  const segments = hero.findAll('.k-split-seg');
  expect(segments.map((s) => s.attributes('style'))).toEqual([
    'width: 36.6667%;',
    'width: 25.0000%;',
    'width: 38.3333%;',
  ]);
  expect(segments[0]?.attributes('aria-label')).toBe('Zarezerwowane: 2,200.00');
  expect(hero.find('.q-card').exists()).toBe(true);
  hero.unmount();
});

test('an overspent month says how far over, and draws no free money', async () => {
  width(true);
  const over = {
    ...safeToSpend,
    income: '1000.00',
    committed: '0.00',
    free: '-500.00',
    spendable: false,
    bar: { committed_pct: '0.0000', spent_pct: '100.0000', free_pct: '0.0000', free_shown: '0.00' },
  };
  mockFetch({ '/api/v1/reports/safe-to-spend': Response.json(over) });
  const hero = await show(SafeToSpend);
  expect(hero.find('.q-card').exists()).toBe(false);
  expect(hero.find('.k-dash-hero').text()).toBe('-500.00 PLN');
  expect(hero.find('.k-hero-rate').text()).toBe(
    '500.00 PLN ponad stan. Średnio wydajesz 74.80 PLN dziennie.',
  );
  expect(hero.findAll('.k-split-seg')).toHaveLength(1);
  const legend = hero
    .findAll('.k-hero-legend')
    .map((key) => key.findAll('span').map((s) => s.text()));
  expect(legend).toEqual([
    ['Zarezerwowane', '0.00'],
    ['Wydane', '1,500.00'],
    ['Wolne', '0.00'],
  ]);
  hero.unmount();
});

test('the year so far, in the member currency', async () => {
  mockFetch({
    '/api/v1/reports/ytd': Response.json({
      year: 2026,
      income: '60000.00',
      expenses: '39000.00',
      net: '21000.00',
      savings_rate_pct: '35.0000',
      top_expense_categories: [],
      start: '2026-01-01',
      end: '2026-12-29',
      empty: false,
    }),
  });
  const card = await show(YtdSummary);
  expect(card.findAll('.k-dash-mini-figure').map((f) => f.text())).toEqual([
    '60,000.00 PLN',
    '39,000.00 PLN',
    '21,000.00 PLN',
    '35.0%',
  ]);
  card.unmount();
});

test('credit utilization, coloured by the level the API gives', async () => {
  const card = {
    id: 4,
    account_id: 11,
    account_name: 'Karta testowa',
    currency: 'PLN',
    current_balance: '-2500.00',
    credit_limit: '10000.00',
    utilization_pct: '0.2500',
    utilization_level: 'low',
    min_payment: '50.00',
    next_due_at: '2027-01-25',
    status: 'on_time',
    statement_day: 1,
    payment_due_day: 25,
    min_payment_pct: '0.0200',
    min_payment_floor: '30.00',
    apr: '0.00',
  };
  mockFetch({
    '/api/v1/credit/cards': [
      Response.json([
        card,
        { ...card, id: 5, utilization_pct: '0.8000', utilization_level: 'high' },
      ]),
      Response.json([]),
    ],
  });
  const widget = await show(CreditUtilization);
  const shares = widget.findAll('.credit-pct');
  expect(shares.map((s) => s.text())).toEqual(['25%', '80%']);
  expect(shares[1]?.classes()).toContain('text-negative');
  widget.unmount();

  const empty = await show(CreditUtilization);
  expect(empty.text()).toContain('Brak kart kredytowych.');
  empty.unmount();
});

test('the trend cards ask for their months, and say when there is no history', async () => {
  const sent = mockFetch({
    [`${D}/net-worth-trend`]: Response.json({ default_currency: 'PLN', history: [] }),
    '/api/v1/reports/savings-rate': Response.json({
      months: [],
      target_pct: '20',
      average_pct: '0',
      empty: true,
    }),
    '/api/v1/reports/cashflow': Response.json(cashflow),
  });
  const worth = await show(NetWorthTrend);
  expect(worth.text()).toContain('Za mało historii.');
  const rate = await show(SavingsRateTrend);
  expect(rate.text()).toContain('Trend stopy oszczędności');
  const flow = await show(CashflowChart);
  expect(flow.text()).toContain('Przepływy, ostatnie 6 miesięcy');
  expect(sent.map((request) => request.path)).toEqual([
    `${D}/net-worth-trend`,
    '/api/v1/reports/savings-rate',
    '/api/v1/reports/cashflow',
  ]);
  for (const widget of [worth, rate, flow]) widget.unmount();
});

test('the phone sketch of the cashflow has bars only, the month in progress in ink', () => {
  const colours = themeColours(document.body);
  const wide = cashflowOption(cashflow, colours, false);
  const narrow = cashflowOption(cashflow, colours, true);
  expect([wide.series].flat()).toHaveLength(3);
  expect([narrow.series].flat()).toHaveLength(2);
  const axis = [narrow.xAxis].flat()[0] as { axisLabel: { formatter: (v: string) => string } };
  expect(axis.axisLabel.formatter('gru')).toBe('{cur|gru}');
  expect(axis.axisLabel.formatter('lis')).toBe('lis');
  // The month in progress: income in ink, spending at full strength; before it faded.
  const [income, expense] = [narrow.series].flat() as { data: unknown[] }[];
  expect(income?.data.at(-1)).toMatchObject({ itemStyle: { color: colours.ink } });
  expect(typeof income?.data[0]).toBe('number');
  expect(expense?.data[0]).toMatchObject({ itemStyle: { opacity: 0.6 } });
  expect(typeof expense?.data.at(-1)).toBe('number');
});

test('every money widget is in the map under its id', () => {
  for (const id of [
    'balance_card',
    'cashflow_chart',
    'credit_utilization',
    'month_card',
    'net_worth_trend',
    'safe_to_spend',
    'savings_rate_trend',
    'ytd_summary',
  ]) {
    expect(widgets[id as WidgetId]).toBeDefined();
  }
});
