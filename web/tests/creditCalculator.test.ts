// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { connectApi } from '../src/api/client';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import CreditCalculatorScreen from '../src/screens/credit-calculator/CreditCalculatorScreen.vue';
import { bodyOf, mockFetch, refusal, session } from './support';

const SIMULATION = '/api/v1/credit/simulation';

const month = (n: number, balance: string) => ({
  month: n,
  date: `2026-${String(n + 9).padStart(2, '0')}-01`,
  payment: '1032.80',
  principal: '972.80',
  interest: '60.00',
  extra: '0.00',
  balance,
});

function loan(monthly: string) {
  return {
    kind: 'equal',
    monthly_payment: monthly,
    first_payment: monthly,
    last_payment: monthly,
    total_interest: '393.58',
    total_cost: '12393.60',
    term: { years: 0, months: 3 },
    schedule: [month(1, '11027.20'), month(2, '10049.60'), month(3, '0.00')],
    overpayment: null,
  };
}

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/credit-calculator',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('pl');
});

async function open(answers: Parameters<typeof mockFetch>[0]) {
  const sent = mockFetch(answers);
  const screen = mount(CreditCalculatorScreen, {
    attachTo: document.body,
    global: {
      plugins: [createPinia(), [Quasar, { plugins: { Notify } }]],
      // A canvas is not drawn here; the e2e tests see the page whole.
      stubs: { EChart: true },
    },
  });
  await flushPromises();
  return { sent, screen };
}

async function submit(): Promise<void> {
  document.querySelector('form')?.dispatchEvent(new Event('submit', { cancelable: true }));
  await flushPromises();
}

test('the page opens with the sample loan worked out', async () => {
  const { sent, screen } = await open({ [SIMULATION]: Response.json(loan('2097.64')) });
  const [first] = sent;
  if (first === undefined) throw new Error('Nothing was sent');
  expect(JSON.parse(await bodyOf(first))).toEqual({
    kind: 'equal',
    principal: '300000.00',
    annual_rate: '7.50',
    term_months: 360,
    extra_payment: '0.00',
  });
  expect(screen.text()).toContain('2,097.64');
  expect(screen.text()).toContain('3 m.');
  screen.unmount();
});

test('a refused loan stands at its field and shows no figures', async () => {
  const { screen } = await open({
    [SIMULATION]: [
      Response.json(loan('2097.64')),
      refusal(422, 'validation_error', {
        field: 'annual_rate',
        message_key: 'credit_calculator.err_rate_range',
      }),
    ],
  });
  await submit();
  expect(screen.text()).toContain('Podaj oprocentowanie od 0 do 50.');
  expect(screen.text()).toContain('Podaj prawidłowe parametry kredytu.');
  expect(screen.text()).not.toContain('2,097.64');
  expect(document.querySelector('.q-table')).toBeNull();
  screen.unmount();
});

test('only the answer to the latest click is shown', async () => {
  let answerFirst: (response: Response) => void = () => undefined;
  const slow = new Promise<Response>((resolve) => (answerFirst = resolve));
  const { screen } = await open({
    [SIMULATION]: [Response.json(loan('2097.64')), slow, Response.json(loan('1032.80'))],
  });
  await submit();
  await submit();
  answerFirst(Response.json(loan('9999.99')));
  await flushPromises();
  expect(screen.text()).toContain('1,032.80');
  expect(screen.text()).not.toContain('9,999.99');
  screen.unmount();
});
