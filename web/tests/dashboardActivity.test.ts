// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The dashboard's activity widgets, each mounted alone: until the page that holds them
 * exists, this is where they are seen whole.
 */
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import type { Component } from 'vue';
import { createMemoryHistory } from 'vue-router';
import { connectApi } from '../src/api/client';
import { loadLanguage, t } from '../src/i18n';
import { reportFailure } from '../src/report';
import { createAppRouter } from '../src/router';
import { screens } from '../src/screens';
import { widgets } from '../src/screens/dashboard/widgets';
import BudgetVarianceMonth from '../src/screens/dashboard/widgets/BudgetVarianceMonth.vue';
import LargestTransactions from '../src/screens/dashboard/widgets/LargestTransactions.vue';
import QuickActions from '../src/screens/dashboard/widgets/QuickActions.vue';
import RecentTransactions from '../src/screens/dashboard/widgets/RecentTransactions.vue';
import TopMerchants from '../src/screens/dashboard/widgets/TopMerchants.vue';
import UpcomingPlanned from '../src/screens/dashboard/widgets/UpcomingPlanned.vue';
import WizardActions from '../src/screens/dashboard/widgets/WizardActions.vue';
import { useSessionStore } from '../src/stores/session';
import { bodyOf, mockFetch, refusal, session } from './support';

const D = '/api/v1/dashboard';
const POST = '/api/v1/payment-calendar/post';

const items = {
  total: 14,
  more: 2,
  items: [
    {
      kind: 'loan_overdue',
      severity: 'danger',
      title_key: 'wizard_actions.loan_overdue_title',
      params: { name: 'Ola', days: 1 },
      href: '/wizard/personal-loans?focus=3',
    },
    {
      kind: 'subscription_renewal_due',
      severity: 'info',
      title_key: 'wizard_actions.subscription_renewal_due_title',
      params: { name: 'Netflix', days: 2 },
      href: '/wizard/subscriptions?focus=9',
    },
  ],
};
const variance = {
  year: 2026,
  month: 12,
  has_budgets: true,
  budgeted_count: 8,
  over_count: 2,
  rows: [
    {
      category: 'Wakacje',
      category_id: 4,
      planned: '200000.00',
      actual: '277951.37',
      overspend: '77951.37',
      spent_pct: 139,
      severity: 'severe',
    },
    {
      category: 'Paliwo',
      category_id: 5,
      planned: '500.00',
      actual: '530.00',
      overspend: '30.00',
      spent_pct: 106,
      severity: 'warning',
    },
  ],
};
const occurrence = {
  account_id: 1,
  account_name: 'mKonto',
  category_name: null,
  frequency: 'once',
  interval: 1,
};
const upcoming = {
  start: '2026-12-29',
  end: '2027-01-12',
  rows: [
    {
      ...occurrence,
      planned_id: 11,
      date: '2026-12-29',
      name: 'Czynsz',
      amount: '-2345.67',
      type: 'expense',
      direction: 'out',
      can_post: true,
    },
    {
      ...occurrence,
      planned_id: 12,
      date: '2027-01-04',
      name: 'Pensja',
      amount: '6000.00',
      type: 'income',
      direction: 'in',
      can_post: false,
    },
    {
      ...occurrence,
      planned_id: 13,
      date: '2027-01-05',
      name: 'Na oszczędności',
      amount: '500.00',
      type: 'transfer',
      direction: 'flat',
      can_post: false,
    },
  ],
};
const recent = {
  rows: [
    {
      id: 1,
      date: '2026-09-26',
      description: 'leaving',
      account: 'mBank',
      category: null,
      type: 'transfer',
      signed_amount: '-500.00',
      tone: 'flat',
    },
    {
      id: 2,
      date: '2026-09-25',
      description: 'Lidl',
      account: 'mBank',
      category: 'Żywność',
      type: 'expense',
      signed_amount: '-1128.74',
      tone: 'out',
    },
  ],
};

const leave = vi.hoisted(() => vi.fn());
vi.mock('../src/browser', () => ({
  leave,
  holdForSignOut: vi.fn(),
  reload: vi.fn(),
  currentPath: () => '/',
}));

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  document.body.innerHTML = '';
  vi.restoreAllMocks();
  leave.mockReset();
  await loadLanguage('en');
  setWidth(1280);
});

/** happy-dom answers `matchMedia` by the window's width. */
function setWidth(width: number): void {
  (window as unknown as { happyDOM: { setViewport(size: object): void } }).happyDOM.setViewport({
    width,
    height: 800,
  });
}

async function open(component: Component) {
  const pinia = createPinia();
  setActivePinia(pinia);
  useSessionStore().replace(session({ currency: 'PLN' }));
  const router = createAppRouter(screens, createMemoryHistory());
  const push = vi.spyOn(router, 'push').mockResolvedValue(undefined);
  const wrapper = mount(component, {
    props: { cols: 2, rows: 2 },
    attachTo: document.body,
    global: { plugins: [pinia, router, [Quasar, { plugins: { Notify } }]] },
  });
  await flushPromises();
  return { wrapper, push };
}

test('the widget map holds the seven activity widgets by their registry ids', () => {
  expect(Object.keys(widgets)).toEqual(
    expect.arrayContaining([
      'budget_variance_month',
      'largest_transactions',
      'quick_actions',
      'recent_transactions',
      'top_merchants',
      'upcoming_planned',
      'wizard_actions',
    ]),
  );
});

test('needs attention is the accent banner on a wide window, its rows controls', async () => {
  mockFetch({ [`${D}/action-items`]: Response.json(items) });
  const { wrapper, push } = await open(WizardActions);

  expect(wrapper.findAll('.k-banner')).toHaveLength(1);
  expect(wrapper.findAll('.k-attention-row')).toHaveLength(0);
  const rows = wrapper.findAll('.k-banner-item');
  expect(rows.map((row) => row.attributes('data-severity'))).toEqual(['danger', 'info']);
  expect(rows[0]?.attributes()).toMatchObject({ role: 'button', tabindex: '0' });
  expect(rows[0]?.text()).toContain('Ola');
  expect(wrapper.text()).toContain(t('dashboard_widgets.wizard_actions_more', { count: 2 }));

  await rows[0]?.trigger('keydown', { key: 'Enter' });
  expect(push).toHaveBeenCalledWith('/wizard/personal-loans?focus=3');
  await rows[1]?.trigger('keydown', { key: ' ' });
  expect(push).toHaveBeenLastCalledWith('/wizard/subscriptions?focus=9');
  await wrapper.get('.k-banner-btn').trigger('click');
  expect(push).toHaveBeenCalledWith('/wizard#attention');
});

test('needs attention is a card of rows with a count on a phone', async () => {
  setWidth(390);
  mockFetch({ [`${D}/action-items`]: Response.json(items) });
  const { wrapper, push } = await open(WizardActions);

  expect(wrapper.findAll('.k-banner')).toHaveLength(0);
  expect(wrapper.get('.k-attention-count').text()).toBe('14');
  const rows = wrapper.findAll('.k-attention-row');
  expect(rows).toHaveLength(3);
  expect(rows[0]?.attributes('data-severity')).toBe('danger');
  await rows[2]?.trigger('click');
  expect(push).toHaveBeenCalledWith('/wizard#attention');
});

test('needs attention says when nothing needs it, and offers to try again on a failure', async () => {
  mockFetch({
    [`${D}/action-items`]: [
      refusal(500, 'internal'),
      Response.json({ total: 0, more: 0, items: [] }),
    ],
  });
  vi.spyOn(Notify, 'create');
  const { wrapper } = await open(WizardActions);

  expect(wrapper.text()).toContain(t('common.load_failed'));
  await wrapper.get('button').trigger('click');
  await flushPromises();
  expect(wrapper.get('.wizard-actions-empty').text()).toBe(
    t('dashboard_widgets.wizard_actions_empty'),
  );
});

test('budget variances colour a row by its severity and write its spend against plan', async () => {
  mockFetch({ [`${D}/budget-variance`]: Response.json(variance) });
  const { wrapper } = await open(BudgetVarianceMonth);

  expect(wrapper.find('.k-amount--out').text()).toBe('+77,951.37');
  expect(wrapper.find('.k-amount--warn').text()).toBe('+30.00');
  expect(wrapper.text()).toContain('277,951.37 / 200,000.00 PLN · 139%');
});

test('on a phone the budgets card counts what went over and shows each percentage', async () => {
  // Covers: KAL-DSH-032
  setWidth(390);
  mockFetch({ [`${D}/budget-variance`]: Response.json(variance) });
  const { wrapper } = await open(BudgetVarianceMonth);

  expect(wrapper.get('.budgets-phone-title').text()).toBe('Budgets, 2 of 8 over');
  expect(wrapper.find('.k-amount--out').text()).toBe('139%');
  expect(wrapper.find('.k-amount--warn').text()).toBe('106%');
  expect(wrapper.text()).not.toContain('200,000.00');
});

test('budget variances tell a month without budgets from one on track', async () => {
  mockFetch({
    [`${D}/budget-variance`]: Response.json({ ...variance, has_budgets: false, rows: [] }),
  });
  expect((await open(BudgetVarianceMonth)).wrapper.text()).toContain(
    t('dashboard_widgets.no_budgets'),
  );
  mockFetch({ [`${D}/budget-variance`]: Response.json({ ...variance, rows: [] }) });
  expect((await open(BudgetVarianceMonth)).wrapper.text()).toContain(
    t('dashboard_widgets.all_on_track'),
  );
});

test('top merchants and largest expenses list their rows', async () => {
  mockFetch({
    [`${D}/top-merchants`]: Response.json({
      start: '2026-11-29',
      last: '2026-12-28',
      rows: [{ name: 'Sklep Wczoraj', amount: '97531.24', count: 1 }],
    }),
    [`${D}/largest-expenses`]: Response.json({
      start: '2026-11-29',
      end: '2026-12-29',
      rows: [
        {
          id: 3,
          date: '2026-12-28',
          label: 'Zakupy wczoraj',
          category: 'Wakacje',
          amount: '97531.24',
        },
      ],
    }),
  });
  const merchants = (await open(TopMerchants)).wrapper;
  expect(merchants.text()).toContain('Sklep Wczoraj');
  expect(merchants.text()).toContain('97,531.24');
  const largest = (await open(LargestTransactions)).wrapper;
  expect(largest.text()).toContain('Zakupy wczoraj');
  expect(largest.text()).toContain('2026-12-28 · Wakacje');
  expect(largest.get('.k-amount--out').text()).toBe('97,531.24 PLN');
});

test('upcoming planned signs by direction and posts only what is due, once', async () => {
  let answer: (response: Response) => void = () => undefined;
  const pending = new Promise<Response>((resolve) => {
    answer = resolve;
  });
  const after = { ...upcoming, rows: upcoming.rows.slice(1) };
  const sent = mockFetch({
    [`${D}/upcoming-planned`]: [Response.json(upcoming), Response.json(after)],
    [POST]: pending,
  });
  const { wrapper } = await open(UpcomingPlanned);
  const notify = vi.spyOn(Notify, 'create');

  const amounts = wrapper.findAll('.k-amount').map((amount) => amount.text());
  expect(amounts).toEqual(['-2,345.67 PLN', '+6,000.00 PLN', '500.00 PLN']);
  expect(wrapper.findAll('.k-amount--neutral')).toHaveLength(1);
  const buttons = wrapper.findAll('button');
  expect(buttons).toHaveLength(1);

  await buttons[0]?.trigger('click');
  await buttons[0]?.trigger('click');
  answer(Response.json({ posted: 1 }));
  await flushPromises();

  const [post, ...again] = sent.filter((request) => request.path === POST);
  expect(again).toHaveLength(0);
  if (post === undefined) throw new Error('nothing was posted');
  expect(JSON.parse(await bodyOf(post))).toEqual({
    occurrences: [{ planned_id: 11, date: '2026-12-29' }],
  });
  expect(notify).toHaveBeenCalledWith(
    expect.objectContaining({ type: 'positive', message: 'Posted "Czynsz".' }),
  );
  expect(wrapper.text()).not.toContain('Czynsz');
});

test('upcoming planned reads the list again when the plan is gone', async () => {
  const sent = mockFetch({
    [`${D}/upcoming-planned`]: [Response.json(upcoming), Response.json({ ...upcoming, rows: [] })],
    [POST]: refusal(404, 'not_found'),
  });
  vi.spyOn(Notify, 'create');
  const { wrapper } = await open(UpcomingPlanned);

  await wrapper.get('button').trigger('click');
  await flushPromises();

  expect(sent.filter((request) => request.path === `${D}/upcoming-planned`)).toHaveLength(2);
  expect(wrapper.text()).toContain(t('dashboard_widgets.nothing_planned'));
});

test('recent transactions are a table dated month-day on a wide window', async () => {
  mockFetch({ [`${D}/recent-transactions`]: Response.json(recent) });
  const { wrapper, push } = await open(RecentTransactions);

  expect(wrapper.findAll('.k-cell-date').map((cell) => cell.text())).toEqual(['09-26', '09-25']);
  const amounts = wrapper.findAll('span.k-amount');
  expect(amounts.map((amount) => amount.text())).toEqual(['-500.00', '-1,128.74']);
  expect(amounts[0]?.classes()).toEqual(['k-amount', 'spa-strong', 'k-amount--neutral']);
  expect(wrapper.get('.k-cell-chip').text()).toBe('Żywność');
  await wrapper.get('button').trigger('click');
  expect(push).toHaveBeenCalledWith('/transactions');
});

test('recent transactions are two-line rows on a phone, without View all', async () => {
  setWidth(390);
  mockFetch({ [`${D}/recent-transactions`]: Response.json(recent) });
  const { wrapper } = await open(RecentTransactions);

  expect(wrapper.find('table').exists()).toBe(false);
  expect(wrapper.find('button').exists()).toBe(false);
  expect(wrapper.findAll('.k-tx-meta').map((meta) => meta.text())).toEqual([
    '26.09',
    '25.09 · Żywność',
  ]);
  expect(wrapper.findAll('.k-tx-amount').map((amount) => amount.text())).toEqual([
    '-500.00',
    '-1,128.74',
  ]);
});

test('quick actions open their six pages', async () => {
  const { wrapper, push } = await open(QuickActions);

  const buttons = wrapper.findAll('button');
  expect(buttons.map((button) => button.text())).toEqual([
    'addAdd Transaction',
    'insightsOpen Forecast',
    'assessmentReports Library',
    'account_balance_walletNet Worth',
    'ruleBudgets',
    'upload_fileImport CSV',
  ]);
  await buttons[4]?.trigger('click');
  expect(push).toHaveBeenCalledWith('/budgets');
  // The import page is a screen of the SPA too: no page load.
  await buttons[5]?.trigger('click');
  expect(push).toHaveBeenCalledWith('/import');
});

test('a widget whose answer is slow holds up no other', async () => {
  mockFetch({
    [`${D}/top-merchants`]: new Promise<Response>(() => undefined),
    [`${D}/largest-expenses`]: Response.json({ start: '2026-11-29', end: '2026-12-29', rows: [] }),
  });
  const slow = (await open(TopMerchants)).wrapper;
  const quick = (await open(LargestTransactions)).wrapper;

  expect(slow.find('.q-skeleton').exists()).toBe(true);
  expect(quick.text()).toContain(t('dashboard_widgets.no_transactions'));
});
