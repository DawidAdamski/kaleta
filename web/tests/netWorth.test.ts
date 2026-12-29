// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { createMemoryHistory, createRouter } from 'vue-router';
import { connectApi } from '../src/api/client';
import type { ChartColours } from '../src/components/charts';
import type { components } from '../src/generated/api';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import NetWorthScreen from '../src/screens/net-worth/NetWorthScreen.vue';
import { netWorthChartOption } from '../src/screens/net-worth/netWorthChart';
import { headline, lineText, monthLabel, sheetCsv } from '../src/screens/net-worth/netWorthText';
import { useSessionStore } from '../src/stores/session';
import { bodyOf, mockFetch, refusal, session } from './support';

type Sheet = components['schemas']['NetWorthSheetResponse'];
type Line = components['schemas']['NetWorthAccountLine'];

const SHEET = '/api/v1/net-worth/sheet';
const ASSETS = '/api/v1/assets/';

const konto: Line = {
  id: 1,
  name: 'Konto osobiste',
  type: 'checking',
  institution_name: 'Bank Przykładowy',
  currency: 'PLN',
  side: 'asset',
  balance: '6000.00',
  amount: '6000.00',
  amount_in_default: '6000.00',
  converted: false,
  rate_known: true,
};
const karta: Line = {
  ...konto,
  id: 2,
  name: 'Karta',
  type: 'credit',
  side: 'liability',
  balance: '-2000.00',
  amount: '2000.00',
  amount_in_default: '2000.00',
};

function sheet(changes: Partial<Sheet> = {}): Sheet {
  return {
    default_currency: 'PLN',
    net_worth: '6000.00',
    total_assets: '8000.00',
    total_liabilities: '2000.00',
    account_assets: '6000.00',
    total_physical_assets: '2000.00',
    total_investments: '0.00',
    delta_30d: '100.00',
    delta_ytd: null,
    split: { accounts: 60, physical: 20, investments: 0, liabilities: 20 },
    assets: [konto],
    liabilities: [karta],
    physical_assets: [
      { id: 5, name: 'Samochód', type: 'vehicle', value: '2000.00', description: '' },
    ],
    investments: [],
    history: [
      { year: 2025, month: 12, total_assets: '7000', total_liabilities: '2000', net_worth: '5000' },
      { year: 2026, month: 1, total_assets: '8000', total_liabilities: '2000', net_worth: '6000' },
    ],
    unrated: [],
    ...changes,
  };
}

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/net-worth',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('en');
});

async function open(answers: Parameters<typeof mockFetch>[0]) {
  const sent = mockFetch(answers);
  const pinia = createPinia();
  setActivePinia(pinia);
  useSessionStore().replace(session({ language: 'en', currency: 'PLN' }));
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/net-worth', component: NetWorthScreen }],
  });
  await router.push('/net-worth');
  const screen = mount(NetWorthScreen, {
    attachTo: document.body,
    global: {
      plugins: [pinia, router, [Quasar, { plugins: { Notify } }]],
      // A canvas is not drawn here; the options have tests of their own below.
      stubs: { EChart: true },
    },
  });
  await flushPromises();
  return { sent, screen };
}

function button(name: string): HTMLElement {
  const all = [...document.querySelectorAll<HTMLElement>('button')];
  const found = all.findLast((b) => (b.getAttribute('aria-label') ?? b.textContent).endsWith(name));
  if (found === undefined) throw new Error(`No button "${name}"`);
  return found;
}

async function click(name: string): Promise<void> {
  button(name).click();
  await flushPromises();
}

async function submit(): Promise<void> {
  document.querySelector('form')?.dispatchEvent(new Event('submit', { cancelable: true }));
  await flushPromises();
}

const colours = { income: '#36684D', expense: '#A44631' } as ChartColours;

test('the liabilities are stacked on the assets, from zero, with no dots', () => {
  const option = netWorthChartOption(sheet().history, colours);
  const series = [option.series].flat() as { stack: string; showSymbol: boolean }[];
  expect(new Set(series.map((s) => s.stack)).size).toBe(1);
  expect(series.every((s) => !s.showSymbol)).toBe(true);
  expect(option).not.toHaveProperty('legend');
  expect((option.yAxis as { min: number }).min).toBe(0);
});

test('the liabilities band says it is stacked, and both fills are as light as 3b draws them', () => {
  const option = netWorthChartOption(sheet().history, colours);
  type Band = { name: string; areaStyle: { opacity: number } };
  const [assets, liabilities] = [option.series].flat() as [Band, Band];
  expect(liabilities.name).toBe('Liabilities (stacked on assets)');
  // Artboard 3b: `opacity=".22"` on the assets, `opacity=".26"` on the liabilities.
  expect(assets.areaStyle.opacity).toBe(0.22);
  expect(liabilities.areaStyle.opacity).toBe(0.26);
});

test('on a phone the lines end without their labels', () => {
  type Ends = { endLabel?: { show?: boolean } }[];
  const wide = [netWorthChartOption(sheet().history, colours).series].flat() as Ends;
  const narrow = [netWorthChartOption(sheet().history, colours, true).series].flat() as Ends;
  expect(wide.every((s) => s?.endLabel?.show)).toBe(true);
  expect(narrow.every((s) => !s?.endLabel?.show)).toBe(true);
});

test('figures, months and a converted account are written as the old page did', () => {
  expect(headline('1234567.89', 'PLN')).toEqual({ whole: '1 234 567', rest: '.89 PLN' });
  expect(monthLabel(2025, 12, true)).toBe('Dec 25');
  expect(monthLabel(2026, 1, false)).toBe('Jan 26');
  expect(monthLabel(2026, 3, false)).toBe('Mar');
  const chf = { ...konto, currency: 'CHF', amount: '100.00', amount_in_default: '450.00' };
  expect(lineText({ ...chf, converted: true }, 'PLN')).toBe('100.00 CHF ≈ 450.00 PLN');
});

test('the CSV lists every line of the totals with its side', () => {
  const file = sheetCsv(sheet());
  expect(file.header).toEqual(['Name', 'Kind', 'Side', 'Amount (PLN)']);
  expect(file.rows).toEqual([
    ['Konto osobiste', 'Account', 'Asset', '6000.00'],
    ['Karta', 'Account', 'Liability', '2000.00'],
    ['Samochód', 'Physical asset', 'Asset', '2000.00'],
  ]);
});

test('the sheet is asked for in the member currency, and a failure offers to try again', async () => {
  const { sent, screen } = await open({ [SHEET]: new Error('offline') });
  expect(sent[0]?.path).toBe(SHEET);
  expect(screen.text()).toContain('Try again');
  screen.unmount();
});

test('an empty sheet says so and draws no bar', async () => {
  const empty = sheet({
    split: null,
    assets: [],
    liabilities: [],
    physical_assets: [],
    unrated: ['Konto w frankach'],
  });
  const { screen } = await open({ [SHEET]: Response.json(empty) });
  expect(screen.text()).toContain('No physical assets added yet.');
  expect(document.querySelector('.nw-split')).toBeNull();
  expect(screen.text()).toContain('No exchange rate is known for Konto w frankach');
  screen.unmount();
});

test('a refused value is shown at its field, and a held Enter saves once', async () => {
  const below = { message_key: 'errors.field.at_least', params: { ge: 0 }, field: 'value' };
  const { sent, screen } = await open({
    [SHEET]: Response.json(sheet()),
    [ASSETS]: refusal(422, 'validation_error', below),
  });
  await click('Add asset');
  const form = document.querySelector('form');
  for (let i = 0; i < 3; i += 1) form?.dispatchEvent(new Event('submit', { cancelable: true }));
  await flushPromises();
  expect(sent.filter((request) => request.method === 'POST')).toHaveLength(1);
  expect(document.querySelector('.q-field--error [role="alert"]')?.textContent).toBe(
    'Enter 0 or more.',
  );
  expect(document.querySelector('form')).not.toBeNull();
  screen.unmount();
});

test('saving an asset deleted meanwhile closes the form and reads the sheet again', async () => {
  const { sent, screen } = await open({
    [SHEET]: [Response.json(sheet()), Response.json(sheet({ physical_assets: [] }))],
    [`${ASSETS}5`]: refusal(404, 'not_found', { message_key: 'errors.asset.not_found' }),
  });
  await click('Edit');
  await submit();
  await vi.waitFor(() => expect(document.querySelector('form')).toBeNull());
  const patch = sent.find((request) => request.method === 'PATCH');
  if (patch === undefined) throw new Error('Nothing was saved');
  // The value was not touched, so it is not sent back.
  expect(JSON.parse(await bodyOf(patch))).not.toHaveProperty('value');
  expect(sent.filter((request) => request.path === SHEET)).toHaveLength(2);
  expect(screen.text()).toContain('No physical assets added yet.');
  screen.unmount();
});
