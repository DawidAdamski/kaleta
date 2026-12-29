// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { createMemoryHistory } from 'vue-router';
import { connectApi } from '../src/api/client';
import { loadLanguage, t } from '../src/i18n';
import { reportFailure } from '../src/report';
import { createAppRouter } from '../src/router';
import BudgetVarianceScreen from '../src/screens/reports/BudgetVarianceScreen.vue';
import LargestTransactionsScreen from '../src/screens/reports/LargestTransactionsScreen.vue';
import { useSessionStore } from '../src/stores/session';
import { mockFetch, session } from './support';

const PERIOD = '/api/v1/reports/period';
const LARGEST = '/api/v1/reports/largest-transactions';
const VARIANCE = '/api/v1/reports/budget-variance';
const period = { year: 2025, month: 5, start: '2025-05-01', end: '2025-05-18', years: [2025] };
const largest = {
  start: '2025-02-17',
  end: '2025-05-18',
  rows: [
    {
      id: 41,
      date: '2025-05-15',
      account_id: 3,
      account: 'mKonto',
      category: 'Dom',
      description: 'Dach, "pilnie"',
      amount: '912345.67',
    },
  ],
};
const variance = {
  year: 2025,
  month: 5,
  rows: [
    {
      category: 'Dom',
      category_id: 7,
      planned: '1000.00',
      actual: '1250.00',
      variance: '-250.00',
      variance_pct: '-25.0000',
      spent_pct: '125.0000',
      over_budget: true,
    },
    {
      category: '—',
      category_id: null,
      planned: '0',
      actual: '40.00',
      variance: '-40.00',
      variance_pct: null,
      spent_pct: null,
      over_budget: false,
    },
  ],
  total_planned: '1000.00',
  total_actual: '1290.00',
  over_budget_count: 1,
};

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/reports',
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
  const router = createAppRouter({}, createMemoryHistory());
  const wrapper = mount(component, {
    attachTo: document.body,
    global: {
      plugins: [pinia, router, [Quasar, { plugins: { Notify } }]],
      stubs: { EChart: true },
    },
  });
  await flushPromises();
  return wrapper;
}

function csvOf(href: string | undefined): string {
  return decodeURIComponent((href ?? '').split(',').slice(1).join(','));
}

test('largest transactions asks for 90 days and 50 rows, and links each to the ledger', async () => {
  mockFetch({ [LARGEST]: Response.json(largest) });
  const asked = addresses();
  const page = await open(LargestTransactionsScreen);

  expect(asked).toEqual([`${LARGEST}?days=90&limit=50`]);
  expect(page.text()).toContain('912,345.67 EUR');
  expect(page.text()).toContain(
    t('reports_lib.largest_window', { start: '2025-02-17', end: '2025-05-18' }),
  );
  const link = page.get('a[href^="/transactions"]');
  expect(link.attributes('href')).toBe(
    '/transactions?account_id=3&date_from=2025-05-15&date_to=2025-05-15&type=expense',
  );
  expect(csvOf(page.get('a[download]').attributes('href'))).toBe(
    '\uFEFFDate,Account,Category,Description,Amount\n' +
      '2025-05-15,mKonto,Dom,"Dach, ""pilnie""",912345.67\n',
  );
});

test('budget variance marks only the rows the API calls over, and exports the percentages', async () => {
  mockFetch({ [PERIOD]: Response.json(period), [VARIANCE]: Response.json(variance) });
  const page = await open(BudgetVarianceScreen);

  const figures = page.findAll('[data-report-figure]').map((figure) => figure.text());
  expect(figures).toEqual(['1,000.00 EUR', '1,290.00 EUR', '1']);
  expect(page.text()).toContain(t('reports_lib.budget_variance_note'));
  const marked = page.findAll('.k-amount--out.spa-strong').map((cell) => cell.text());
  expect(marked).toEqual(['-250.00 EUR']);
  const link = page.get('a[download]');
  expect(link.attributes('download')).toBe('budget_variance_2025_05.csv');
  expect(csvOf(link.attributes('href'))).toBe(
    '\uFEFFCategory,Planned,Actual,Variance,variance_pct\n' +
      'Dom,1000.00,1250.00,-250.00,-25.0%\n' +
      '—,0,40.00,-40.00,—\n',
  );
});
