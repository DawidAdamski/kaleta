// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { connectApi } from '../src/api/client';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import CreditScreen from '../src/screens/credit/CreditScreen.vue';
import { bodyOf, mockFetch, refusal, session } from './support';

const CARDS = '/api/v1/credit/cards';
const CARD = `${CARDS}/4`;
const LOANS = '/api/v1/credit/loans';
const FREE = '/api/v1/credit/accounts';
const SCHEDULE = `${LOANS}/9/schedule`;

const card = {
  id: 4,
  account_id: 11,
  account_name: 'Pusta karta',
  currency: 'PLN',
  current_balance: '0.00',
  credit_limit: '3000.00',
  utilization_pct: '0.0000',
  utilization_level: 'low',
  min_payment: '0.00',
  next_due_at: '2027-01-25',
  status: 'on_time',
  statement_day: 1,
  payment_due_day: 25,
  min_payment_pct: '0.0200',
  min_payment_floor: '30.00',
  apr: '0.00',
};
const loan = {
  id: 9,
  account_id: 12,
  account_name: 'Kredyt',
  currency: 'PLN',
  principal: '12000.00',
  apr: '6.00',
  term_months: 12,
  monthly_payment: '1032.80',
  start_date: '2026-09-01',
  months_elapsed: 3,
  progress: '0.2500',
  remaining_balance: '9066.99',
  next_due_at: '2027-01-01',
  status: 'grace',
};
const mKarta = { id: 21, name: 'mKarta', currency: 'PLN', balance: '-750.50' };
const row = (month: number) => ({
  month,
  date: '2026-09-01',
  payment: '1032.80',
  principal_paid: '972.80',
  interest_paid: '60.00',
  remaining_principal: '11027.20',
});

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/credit',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('pl');
});

async function open(answers: Parameters<typeof mockFetch>[0]) {
  const sent = mockFetch({
    [CARDS]: Response.json([]),
    [LOANS]: Response.json([]),
    [FREE]: Response.json([]),
    ...answers,
  });
  const screen = mount(CreditScreen, {
    attachTo: document.body,
    global: { plugins: [createPinia(), [Quasar, { plugins: { Notify } }]] },
  });
  await flushPromises();
  return { sent, screen };
}

async function click(name: string): Promise<void> {
  const all = [...document.querySelectorAll<HTMLElement>('button, [role="tab"], .q-item')];
  const found = all.findLast((b) => (b.getAttribute('aria-label') ?? b.textContent).includes(name));
  if (found === undefined) throw new Error(`No button "${name}"`);
  found.click();
  await flushPromises();
}

async function submit(): Promise<void> {
  document.querySelector('form')?.dispatchEvent(new Event('submit', { cancelable: true }));
  await flushPromises();
}

const formGone = () => vi.waitFor(() => expect(document.querySelector('form')).toBeNull());

test('empty lists say how to begin', async () => {
  const { screen } = await open({});
  expect(screen.text()).toContain('Brak kart kredytowych.');
  await click('Pożyczki');
  expect(document.body.textContent).toContain('Brak pożyczek.');
  screen.unmount();
});

test('a new card goes on the account without a card, when there is one', async () => {
  const { sent, screen } = await open({
    [FREE]: [Response.json([mKarta]), Response.json([])],
    [CARDS]: [Response.json([]), Response.json({ ...card, account_id: 21 }, { status: 201 })],
  });
  await click('Nowa karta');
  const chosen = document.querySelector('[role="radio"][aria-checked="true"]');
  expect(chosen?.getAttribute('aria-label')).toBe('Użyj istniejącego konta kredytowego');
  expect(document.querySelector('.q-dialog')?.textContent).toContain('mKarta');
  await submit();
  await formGone();
  const post = sent.find(({ method }) => method === 'POST');
  if (post === undefined) throw new Error('Nothing was sent');
  expect(JSON.parse(await bodyOf(post))).toMatchObject({ account_id: 21, name: null });
  screen.unmount();
});

test('a card that is gone closes the form and reads the list again', async () => {
  const { screen } = await open({
    [CARDS]: [Response.json([card]), Response.json([])],
    [CARD]: refusal(404, 'not_found'),
  });
  await click('Edytuj kartę');
  await submit();
  await formGone();
  expect(screen.text()).toContain('Brak kart kredytowych.');
  screen.unmount();
});

test("a loan's schedule is read when it is opened, its first six months", async () => {
  const { sent, screen } = await open({
    [LOANS]: Response.json([loan]),
    [SCHEDULE]: Response.json({ total: 12, rows: [1, 2, 3, 4, 5, 6].map(row) }),
  });
  await click('Pożyczki');
  expect(document.body.textContent).toContain('Pozostało wg harmonogramu: 9,066.99 PLN');
  expect(sent.some(({ path }) => path === SCHEDULE)).toBe(false);
  await click('Harmonogram spłat');
  await vi.waitFor(() => expect(document.body.textContent).toContain('+ 6 kolejnych wierszy'));
  expect(sent.filter(({ path }) => path === SCHEDULE)).toHaveLength(1);
  screen.unmount();
});
