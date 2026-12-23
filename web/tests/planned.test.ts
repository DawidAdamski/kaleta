// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { createMemoryHistory, createRouter } from 'vue-router';
import { connectApi } from '../src/api/client';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import PlannedScreen from '../src/screens/planned/PlannedScreen.vue';
import { changeText, repeats, signedListText } from '../src/screens/planned/plannedText';
import { useSessionStore } from '../src/stores/session';
import { bodyOf, mockFetch, refusal, session } from './support';

const PLANS = '/api/v1/planned-transactions/';
const DRIFTS = '/api/v1/planned-transactions/price-drifts';

function plan(id: number, name: string, changes: object = {}) {
  return {
    id,
    name,
    amount: '49.00',
    signed_amount: '-49.00',
    type: 'expense',
    account_id: 1,
    account_name: 'PKO Konto',
    target_account_id: null,
    target_account_name: null,
    category_id: null,
    category_name: null,
    description: null,
    payee_id: null,
    payee_name: null,
    frequency: 'monthly',
    interval: 1,
    start_date: '2099-01-15',
    end_date: null,
    is_active: true,
    next_occurrence: '2099-01-15',
    created_at: '2026-12-01T10:00:00Z',
    updated_at: '2026-12-01T10:00:00Z',
    ...changes,
  };
}

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/planned',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('en');
});

async function open(answers: Parameters<typeof mockFetch>[0]) {
  const sent = mockFetch({
    [PLANS]: Response.json([plan(1, 'Netflix')]),
    [DRIFTS]: Response.json([]),
    '/api/v1/accounts/': Response.json([]),
    '/api/v1/categories/options': Response.json([]),
    '/api/v1/payees/': Response.json([]),
    ...answers,
  });
  const pinia = createPinia();
  setActivePinia(pinia);
  useSessionStore().replace(session({ payment_calendar_overdue_days: 14 }));
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/planned', component: PlannedScreen }],
  });
  await router.push('/planned');
  const screen = mount(PlannedScreen, {
    attachTo: document.body,
    global: { plugins: [pinia, router, [Quasar, { plugins: { Notify } }]] },
  });
  await flushPromises();
  return { sent, screen };
}

function button(name: string): HTMLElement {
  const found = document.querySelector<HTMLElement>(`button[aria-label="${name}"]`);
  if (found === null) throw new Error(`No button ${name}`);
  return found;
}

test('an empty list says how to begin', async () => {
  const { screen } = await open({ [PLANS]: Response.json([]) });
  expect(document.body.textContent).toContain('No planned transactions yet.');
  expect(document.querySelector('table')).toBeNull();
  screen.unmount();
});

test('a list that fails to load offers to try again', async () => {
  const { screen } = await open({ [PLANS]: refusal(500, 'internal_error') });
  expect(document.body.textContent).toContain('Try again');
  screen.unmount();
});

test('post due looks back as far as Settings says, once for a double click', async () => {
  let answer: (value: Response) => void = () => undefined;
  const posted = new Promise<Response>((resolve) => (answer = resolve));
  const { sent, screen } = await open({ [`${PLANS}1/post-due`]: posted });
  const notify = vi.spyOn(Notify, 'create');

  button('Post due').click();
  button('Post due').click();
  answer(Response.json({ posted: 2 }));
  await flushPromises();

  const posts = sent.filter((request) => request.path === `${PLANS}1/post-due`);
  expect(posts).toHaveLength(1);
  expect(notify).toHaveBeenCalledWith({
    type: 'positive',
    message: 'Posted 2 due occurrence(s) for "Netflix".',
  });
  screen.unmount();
});

test('the amount of an edit is sent only when it was changed', async () => {
  const { sent, screen } = await open({
    [`${PLANS}1`]: Response.json(plan(1, 'Netflix')),
  });
  button('Edit').click();
  await flushPromises();
  document.querySelector('form')?.dispatchEvent(new Event('submit', { cancelable: true }));
  await flushPromises();

  const puts = sent.filter((request) => request.method === 'PUT');
  expect(puts).toHaveLength(1);
  const body = JSON.parse(
    await Promise.all(puts.map(bodyOf)).then((all) => all.join('')),
  ) as Record<string, unknown>;
  expect(body).not.toHaveProperty('amount');
  expect(body).toMatchObject({ name: 'Netflix', interval: 1, end_date: null, payee_id: null });
  screen.unmount();
});

test('plans are written as the old list wrote them', () => {
  expect(signedListText('7200.00')).toBe('+7,200.00');
  expect(signedListText('-1234.5')).toBe('-1,234.50');
  expect(changeText('10.0')).toBe('+10.0');
  expect(changeText('-12.5')).toBe('-12.5');
  expect(repeats('weekly', 1)).toBe('Weekly');
  expect(repeats('monthly', 2)).toBe('every 2 × Monthly');
});
