// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { defineComponent, h } from 'vue';
import { createMemoryHistory, createRouter, RouterView } from 'vue-router';
import { connectApi } from '../src/api/client';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import { parseQuery, queryOf } from '../src/screens/transactions/ledgerQuery';
import TransactionsScreen from '../src/screens/transactions/TransactionsScreen.vue';
import { useSessionStore } from '../src/stores/session';
import { bodyOf, mockFetch, refusal, session } from './support';
import { t } from '../src/i18n';

const LEDGER = '/api/v1/ledger';
const NET = '/api/v1/ledger/net';
const DELETE = '/api/v1/transactions/bulk/delete';

function row(id: number | null, changes: object = {}) {
  return {
    id,
    date: '2026-07-02',
    amount: '-128.74',
    currency: 'PLN',
    type: 'expense',
    transfer_direction: null,
    account_id: 1,
    account_name: 'PKO Konto',
    category: { id: 5, name: 'Jedzenie', label: 'Jedzenie' },
    splits: [],
    payee_id: null,
    payee_name: null,
    description: `Zakupy ${id}`,
    notes: null,
    has_notes: false,
    tags: [],
    user_id: 1,
    linked_transaction_id: null,
    is_internal_transfer: false,
    planned_transaction_id: null,
    investment_contribution: false,
    counts_in_net: true,
    planned: null,
    ...changes,
  };
}

const planned = row(null, {
  date: '2026-07-04',
  amount: '-2500.00',
  description: 'Czynsz',
  counts_in_net: false,
  planned: { key: 'planned:9:2026-07-04', plan_id: 9, plan_name: 'Czynsz', days_ahead: 2 },
});
const pln = row(1);
const eur = row(2, { currency: 'EUR', amount: '-20.00', account_name: 'Revolut EUR' });
const zero = row(3, { amount: '0.00', description: 'Zero' });

function ledger(changes: object = {}) {
  return {
    rows: [planned, pln, eur, zero],
    groups: [
      {
        key: '2026-06-29',
        start: '2026-06-29',
        end: '2026-07-05',
        index: 27,
        first_row: 0,
        row_count: 4,
        nets: [
          { currency: 'EUR', net: '-20.00' },
          { currency: 'PLN', net: '-128.74' },
        ],
      },
    ],
    grouping: 'week',
    total: 3,
    page: 1,
    page_size: 50,
    pages: 2,
    upcoming_count: 1,
    search_truncated: false,
    ...changes,
  };
}

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/transactions',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('en');
});

async function open(answers: Parameters<typeof mockFetch>[0], path = '/transactions') {
  const sent = mockFetch({
    [LEDGER]: Response.json(ledger()),
    '/api/v1/accounts/': Response.json([
      { id: 1, name: 'PKO Konto', currency: 'PLN' },
      { id: 2, name: 'Revolut EUR', currency: 'EUR' },
    ]),
    '/api/v1/categories/options': Response.json([]),
    '/api/v1/tags/': Response.json([]),
    '/api/v1/ledger/members': Response.json({
      members: [{ id: 1, name: 'Anna' }],
      is_household: false,
    }),
    ...answers,
  });
  const pinia = createPinia();
  setActivePinia(pinia);
  useSessionStore().replace(session());
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/transactions', component: TransactionsScreen }],
  });
  await router.push(path);
  const screen = mount(defineComponent({ render: () => h(RouterView) }), {
    attachTo: document.body,
    global: { plugins: [pinia, router, [Quasar, { plugins: { Notify } }]] },
  });
  await flushPromises();
  return { sent, screen, router };
}

function find(selector: string, index = 0): HTMLElement {
  const found = document.querySelectorAll<HTMLElement>(selector)[index];
  if (found === undefined) throw new Error(`Nothing matches ${selector} [${index}]`);
  return found;
}

async function click(selector: string, index = 0): Promise<void> {
  find(selector, index).click();
  await flushPromises();
}

function ledgerCalls(sent: { path: string }[]): number {
  return sent.filter((one) => one.path === LEDGER).length;
}

test('the address carries the filters, and only what it may', () => {
  const defaults = { page_size: 50, grouping: 'none' } as const;
  const parsed = parseQuery(
    {
      account_id: ['3', '3', '0', 'x', '2147483648'],
      type: ['expense', 'gift'],
      date_from: '2026-06-01',
      date_to: 'tomorrow',
      page: '-2',
      page_size: '500',
      grouping: 'year',
    },
    defaults,
  );
  expect(parsed).toMatchObject({
    account_ids: [3],
    types: ['expense'],
    date_from: '2026-06-01',
    date_to: null,
    page: 1,
    page_size: 500,
    grouping: 'none',
  });
  expect(queryOf(parsed, defaults)).toEqual({
    account_id: ['3'],
    type: ['expense'],
    date_from: '2026-06-01',
    page_size: '500',
  });
});

test('a band and a selection show one net per currency (KAL-TXN-034)', async () => {
  const { sent, screen } = await open({
    [NET]: Response.json({
      count: 2,
      nets: [
        { currency: 'EUR', net: '-20.00' },
        { currency: 'PLN', net: '-128.74' },
      ],
    }),
  });
  expect(find('.k-sep-row').textContent).toContain('Week 27 · 29 June – 5 July');
  expect(find('.k-sep-row').textContent).toContain('-20.00 EUR · -128.74 PLN');
  // The planned row has no checkbox: three boxes for three recorded rows.
  expect(document.querySelectorAll('tbody .q-checkbox')).toHaveLength(3);
  await click('tbody .q-checkbox', 0);
  await click('tbody .q-checkbox', 1);
  const asked = sent.filter((one) => one.path === NET).at(-1);
  expect(asked && JSON.parse(await bodyOf(asked))).toEqual({ ids: [1, 2] });
  expect(find('[data-selected-total]').textContent).toContain('-20.00 EUR');
  expect(find('[data-selected-total]').textContent).toContain('-128.74 PLN');
  screen.unmount();
});

test('a zero has no sign and no direction', async () => {
  const { screen } = await open({});
  const amounts = [...document.querySelectorAll('.ledger-amount span')];
  const zeroCell = amounts.find((one) => one.textContent === '0.00');
  expect(zeroCell?.className).toBe('k-amount--neutral');
  expect(amounts.some((one) => one.textContent === '-128.74')).toBe(true);
  screen.unmount();
});

test('a delete is all or none; after a refusal the ledger is read again', async () => {
  const { sent, screen } = await open({
    [NET]: Response.json({ count: 1, nets: [] }),
    [DELETE]: refusal(404, 'not_found'),
  });
  await click('tbody .q-checkbox', 0);
  const before = ledgerCalls(sent);
  await click('[data-selection-bar] .k-selection-action--danger');
  await click('.q-dialog .bg-negative');
  const deleted = sent.find((one) => one.path === DELETE);
  expect(deleted && JSON.parse(await bodyOf(deleted))).toEqual({ transaction_ids: [1] });
  expect(ledgerCalls(sent)).toBe(before + 1);
  expect(document.querySelector('[data-selection-bar]')).toBeNull();
  screen.unmount();
});

test('a new filter drops the selection and starts at the first page', async () => {
  const { screen, router } = await open(
    { [NET]: Response.json({ count: 1, nets: [] }) },
    '/transactions?page=2',
  );
  await click('tbody .q-checkbox', 0);
  expect(document.querySelector('[data-selection-bar]')).not.toBeNull();
  await router.replace('/transactions?page=2&type=income');
  await flushPromises();
  expect(document.querySelector('[data-selection-bar]')).toBeNull();
  screen.unmount();
});

test('an older answer does not paint over a newer one', async () => {
  let late: (response: Response) => void = () => undefined;
  const slow = new Promise<Response>((resolve) => (late = resolve));
  const { screen, router } = await open({
    [LEDGER]: [Response.json(ledger()), slow, Response.json(ledger({ rows: [eur] }))],
  });
  await router.replace('/transactions?search=Zak');
  await router.replace('/transactions?search=Zakupy');
  await flushPromises();
  late(Response.json(ledger({ rows: [pln] })));
  await flushPromises();
  const shown = [...document.querySelectorAll('tbody tr.ledger-row')].map((tr) => tr.textContent);
  expect(shown).toHaveLength(1);
  expect(shown[0]).toContain('Revolut EUR');
  screen.unmount();
});

test('PageDown and PageUp turn the pages, not past the ends', async () => {
  const { screen, router } = await open({});
  document.dispatchEvent(new KeyboardEvent('keydown', { key: 'PageUp' }));
  await flushPromises();
  expect(router.currentRoute.value.query.page).toBeUndefined();
  document.dispatchEvent(new KeyboardEvent('keydown', { key: 'PageDown' }));
  await flushPromises();
  expect(router.currentRoute.value.query.page).toBe('2');
  screen.unmount();
});

test('?new=1 opens the form and leaves the address', async () => {
  const { screen, router } = await open(
    {
      '/api/v1/payees/': Response.json([]),
      '/api/v1/session/new-transaction': Response.json({ account_id: null, date: null }),
    },
    '/transactions?new=1&account_id=1',
  );
  await flushPromises();
  expect(router.currentRoute.value.query).toEqual({ account_id: '1' });
  const form = document.querySelector('[role="dialog"]');
  expect(form?.textContent).toContain(t('transactions.add'));
  screen.unmount();
});
