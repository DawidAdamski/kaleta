// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { createMemoryHistory, createRouter } from 'vue-router';
import { connectApi } from '../src/api/client';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import FundReservoir from '../src/screens/wizard/safety-funds/FundReservoir.vue';
import FundsScreen from '../src/screens/wizard/safety-funds/FundsScreen.vue';
import IrregularFundScreen from '../src/screens/wizard/safety-funds/IrregularFundScreen.vue';
import { useSessionStore } from '../src/stores/session';
import { bodyOf, mockFetch, refusal, session } from './support';

const BOARD = '/api/v1/reserve-funds/board';

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/wizard/safety-funds',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('en');
});

function level(state: string, percent: number, fill: string, width = '1') {
  return { state, percent, fill, width } as const;
}

function reservoir(current: string, target: string, state: string, percent: number, fill: string) {
  return mount(FundReservoir, {
    props: {
      name: 'Poduszka',
      current,
      target,
      currency: 'PLN',
      level: level(state, percent, fill) as never,
    },
    global: { plugins: [Quasar] },
  });
}

test('a half-full reservoir names its figures and draws half its basin', () => {
  const drawn = reservoir('1500.00', '3000.00', 'partial', 50, '0.50');
  const svg = drawn.get('svg');
  expect(svg.attributes('role')).toBe('img');
  expect(svg.attributes('aria-label')).toBe('Poduszka: 1,500.00 of 3,000.00 PLN, 50%');
  expect(drawn.get('title').text()).toBe('Poduszka: 1,500.00 of 3,000.00 PLN, 50%');
  expect(drawn.get('text.k-reservoir__label').text()).toBe('50%');
  // Inner basin: 132 − 4 − 18 = 110 px; half of it is water.
  expect(drawn.get('rect.k-reservoir__water').attributes('height')).toBe('55.00');
});

test('an overfunded reservoir spills, a full one does not', () => {
  const over = reservoir('3900.00', '3000.00', 'overflow', 130, '1');
  expect(over.find('path.k-reservoir__spill').exists()).toBe(true);
  expect(over.get('text.k-reservoir__label').text()).toBe('130% — over target');
  const full = reservoir('3000.00', '3000.00', 'full', 100, '1');
  expect(full.get('svg').attributes('data-state')).toBe('full');
  expect(full.find('path.k-reservoir__spill').exists()).toBe(false);
});

test('a reservoir with no level draws no water and says why under the basin', () => {
  const drawn = reservoir('0.00', '0.00', 'unavailable', 0, '0');
  expect(drawn.find('rect.k-reservoir__water').exists()).toBe(false);
  expect(drawn.find('path.k-reservoir__wave').exists()).toBe(false);
  expect(drawn.get('text.k-reservoir__label').text()).toBe('—');
  expect(drawn.get('.k-reservoir__note').text()).toBe('No target or backing account');
});

test('the width of a reservoir follows its share of the largest target', () => {
  const narrow = mount(FundReservoir, {
    props: {
      name: 'x',
      current: '1',
      target: '2',
      currency: 'PLN',
      level: level('partial', 50, '0.50', '0.5') as never,
    },
    global: { plugins: [Quasar] },
  });
  expect(narrow.get('svg').attributes('width')).toBe('260');
});

function card(id: number, name: string, changes: object = {}) {
  return {
    id,
    name,
    kind: 'emergency',
    target_amount: '3000.00',
    backing_mode: 'account',
    backing_account_id: 1,
    backing_category_id: null,
    emergency_multiplier: 3,
    target_from_spending: false,
    target_date: null,
    is_archived: false,
    archived_at: null,
    current_balance: '1500.00',
    progress_pct: '0.50',
    months_of_coverage: null,
    months_left: null,
    monthly_pace: null,
    backing_account_name: 'Gotówka',
    currency: 'PLN',
    percent: 50,
    status: 'warning',
    survival_months: '1.5',
    month_ticks: [33, 67],
    goal_state: null,
    release_account_id: null,
    reservoir: level('partial', 50, '0.50'),
    ...changes,
  };
}

function board(funds: object[], archived: object[] = []) {
  return Response.json({ funds, archived, monthly_spending: '5200.00', spending_targets: [] });
}

async function openFunds(path: string, answers: Parameters<typeof mockFetch>[0]) {
  const sent = mockFetch({
    '/api/v1/accounts/': Response.json([]),
    ...answers,
  });
  const pinia = createPinia();
  setActivePinia(pinia);
  useSessionStore().replace(session());
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/wizard/safety-funds', component: FundsScreen },
      { path: '/wizard/safety-funds/:fund_id', component: IrregularFundScreen },
    ],
  });
  await router.push(path);
  const screen = mount(path.includes('/safety-funds/') ? IrregularFundScreen : FundsScreen, {
    attachTo: document.body,
    global: { plugins: [pinia, router, [Quasar, { plugins: { Notify } }]] },
  });
  await flushPromises();
  return { sent, screen, router };
}

test('the cards say what the board says, and the focused one is marked', async () => {
  const { screen } = await openFunds('/wizard/safety-funds?focus=2', {
    [BOARD]: board([card(1, 'Poduszka'), card(2, 'Gotówka w domu')]),
  });
  expect(document.body.textContent).toContain('1,500.00 / 3,000.00');
  expect(document.body.textContent).toContain('You will survive 1.5 / 3 months');
  expect(document.querySelectorAll('[data-fund-id="1"] .fund-tick')).toHaveLength(2);
  const marked = [...document.querySelectorAll('.fund-card--focused')];
  expect(marked.map((element) => element.getAttribute('data-fund-id'))).toEqual(['2']);
  screen.unmount();
});

test('the goals filter asks the board for goals only', async () => {
  const { sent, screen } = await openFunds('/wizard/safety-funds?show=goals&layout=reservoirs', {
    [BOARD]: board([card(1, 'Wakacje', { kind: 'vacation' })]),
  });
  const asked = sent.find((request) => request.path === BOARD);
  expect(asked).toBeDefined();
  expect(document.querySelector('svg.k-reservoir')).not.toBeNull();
  expect(document.body.textContent).toContain('Add goal');
  screen.unmount();
});

test('a board that fails to load offers to try again', async () => {
  const { screen } = await openFunds('/wizard/safety-funds', {
    [BOARD]: refusal(500, 'internal_error'),
  });
  expect(document.body.textContent).toContain('Try again');
  screen.unmount();
});

test('an address that is no irregular fund goes back to the funds', async () => {
  const { router, screen } = await openFunds('/wizard/safety-funds/5', {
    '/api/v1/reserve-funds/5/plan': refusal(422, 'validation_error'),
    '/api/v1/reserve-funds/5/suggestions': refusal(422, 'validation_error'),
    '/api/v1/reserve-funds/5/folded-groups': Response.json({ groups: [] }),
    '/api/v1/categories/options': Response.json([]),
  });
  const notify = vi.spyOn(Notify, 'create');
  await flushPromises();
  expect(router.currentRoute.value.path).toBe('/wizard/safety-funds');
  expect(notify).not.toHaveBeenCalled();
  screen.unmount();
});

test('editing a fund kept in an envelope leaves its backing alone', async () => {
  const envelope = card(3, 'Koperta', {
    backing_mode: 'envelope',
    backing_account_id: null,
    backing_category_id: 7,
    backing_account_name: null,
  });
  const { sent, screen } = await openFunds('/wizard/safety-funds', {
    [BOARD]: board([envelope]),
    '/api/v1/accounts/': Response.json([{ id: 1, name: 'Gotówka', currency: 'PLN' }]),
    '/api/v1/reserve-funds/3': Response.json(envelope),
  });
  const edit = document.querySelector<HTMLButtonElement>(
    '[data-fund-id="3"] button[aria-label="Edit"]',
  );
  expect(edit).not.toBeNull();
  edit?.click();
  await flushPromises();
  document.querySelector('form')?.dispatchEvent(new Event('submit', { cancelable: true }));
  await flushPromises();
  const put = sent.find((request) => request.method === 'PUT');
  if (put === undefined) throw new Error('The edit was not sent');
  const body = JSON.parse(await bodyOf(put)) as Record<string, unknown>;
  expect(body.name).toBe('Koperta');
  expect(body).not.toHaveProperty('backing_mode');
  expect(body).not.toHaveProperty('backing_account_id');
  screen.unmount();
});
