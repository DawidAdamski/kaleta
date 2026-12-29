// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { connectApi } from '../src/api/client';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import InvestmentsScreen from '../src/screens/investments/InvestmentsScreen.vue';
import { percentText, plainNumber } from '../src/screens/investments/investText';
import { useSessionStore } from '../src/stores/session';
import { bodyOf, mockFetch, session } from './support';

const LIST = '/api/v1/holdings/';
const TOTALS = '/api/v1/holdings/totals';
const CANDIDATES = '/api/v1/holdings/contribution-candidates';
const holding = {
  id: 3,
  name: 'Fundusz Klonowy Akcji',
  symbol: 'FKA',
  kind: 'fund',
  currency: 'EUR',
  note: '',
  archived: false,
  created_at: '2026-12-01T10:00:00Z',
  updated_at: '2026-12-01T10:00:00Z',
  units: '2.50000000',
  cost_basis: '1000.00',
  unit_price: '420.000000',
  value: '1050.00',
  gain: '50.00',
  gain_pct: '5.00',
  purchases: [
    {
      id: 11,
      holding_id: 3,
      purchased_on: '2026-11-02',
      units: '2.50000000',
      unit_price: '400.000000',
      transaction_id: null,
    },
  ],
  valuations: [],
};
const totals = [{ currency: 'EUR', value: '1050.00', cost_basis: '1000.00', gain: '50.00' }];

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/investments',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('en');
});

afterEach(() => {
  document.body.innerHTML = '';
});

async function open(answers: Parameters<typeof mockFetch>[0]) {
  const sent = mockFetch(answers);
  const pinia = createPinia();
  setActivePinia(pinia);
  useSessionStore().replace(session({ currency: 'EUR' }));
  const screen = mount(InvestmentsScreen, {
    attachTo: document.body,
    global: { plugins: [pinia, [Quasar, { plugins: { Notify } }]] },
  });
  await flushPromises();
  return { sent, screen };
}

function button(name: string): HTMLElement {
  const all = [...document.querySelectorAll<HTMLElement>('button')];
  const found = all.findLast((b) => (b.getAttribute('aria-label') ?? b.textContent).includes(name));
  if (found === undefined) throw new Error(`No button "${name}"`);
  return found;
}

test('units and percentages are written as the old page wrote them', () => {
  expect(plainNumber('10.00000000')).toBe('10');
  expect(plainNumber('0.12345678')).toBe('0.12345678');
  expect(plainNumber('0.00000000')).toBe('0');
  expect(percentText('12.61')).toBe('+12.61%');
  expect(percentText('-11.61')).toBe('-11.61%');
});

test('a list that does not load can be asked for again', async () => {
  const { screen } = await open({
    [LIST]: Response.json({ error: { code: 'x', message: 'x' } }, { status: 500 }),
    [TOTALS]: Response.json(totals),
  });
  expect(screen.find('[data-testid="holding-3"]').exists()).toBe(false);
  expect(screen.text()).toContain('Try again');
  screen.unmount();
});

test('with no payment to link, the picker does not open', async () => {
  const { screen } = await open({
    [LIST]: Response.json([holding]),
    [TOTALS]: Response.json(totals),
    [CANDIDATES]: Response.json([]),
  });
  const notify = vi.spyOn(Notify, 'create');
  document.querySelector<HTMLElement>('.q-expansion-item .q-item')?.click();
  const link = await vi.waitFor(() => {
    const found = document.querySelector<HTMLElement>('[data-testid="link-11"]');
    if (found === null) throw new Error('The purchases are not open');
    return found;
  });
  link.click();
  await flushPromises();
  expect(notify).toHaveBeenCalledWith(
    expect.objectContaining({ type: 'warning', message: expect.stringContaining('no unlinked') }),
  );
  expect(document.querySelector('form')).toBeNull();
  screen.unmount();
});

test('a new holding starts in the member currency and sends what was typed', async () => {
  const { sent, screen } = await open({
    [LIST]: [Response.json([]), Response.json(holding, { status: 201 }), Response.json([holding])],
    [TOTALS]: [Response.json([]), Response.json(totals)],
  });
  expect(screen.text()).toContain('No holdings yet');
  button('Add holding').click();
  await flushPromises();
  const inputs = [...document.querySelectorAll<HTMLInputElement>('form input')];
  const byLabel = (label: string): HTMLInputElement => {
    const found = inputs.find((input) => input.getAttribute('aria-label') === label);
    if (found === undefined) throw new Error(`No field "${label}"`);
    return found;
  };
  expect(byLabel('Currency').value).toBe('EUR');
  for (const [label, value] of [
    ['Name', 'Fundusz Klonowy Akcji'],
    ['Units', '2,5'],
    ['Unit price', '400'],
  ] as const) {
    byLabel(label).value = value;
    byLabel(label).dispatchEvent(new Event('input'));
  }
  document.querySelector('form')?.dispatchEvent(new Event('submit', { cancelable: true }));
  await flushPromises();
  const posted = sent.filter((one) => one.method === 'POST');
  expect(posted).toHaveLength(1);
  const [post] = posted;
  if (post === undefined) throw new Error('Nothing was posted');
  expect(JSON.parse(await bodyOf(post))).toEqual({
    name: 'Fundusz Klonowy Akcji',
    symbol: '',
    kind: 'etf',
    currency: 'EUR',
    note: '',
    first_purchase: { purchased_on: expect.any(String), units: '2.5', unit_price: '400' },
  });
  await vi.waitFor(() => expect(document.querySelector('form')).toBeNull());
  expect(screen.find('[data-testid="holding-3"]').exists()).toBe(true);
  screen.unmount();
});
