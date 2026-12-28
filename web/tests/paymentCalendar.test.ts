// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { connectApi } from '../src/api/client';
import type { components } from '../src/generated/api';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import PaymentCalendarScreen from '../src/screens/payment-calendar/PaymentCalendarScreen.vue';
import { useSessionStore } from '../src/stores/session';
import { bodyOf, mockFetch, refusal, session } from './support';

type Month = components['schemas']['CalendarMonthResponse'];

const MONTH = '/api/v1/payment-calendar/month';
const POST_DUE = '/api/v1/payment-calendar/post-due';
const POST = '/api/v1/payment-calendar/post';

type Occurrence = components['schemas']['CalendarOccurrence'];

/** A plan's occurrence on a day; due unless `can_post` says otherwise. */
function occurrence(planned_id: number, date: string, changes: Partial<Occurrence> = {}) {
  return {
    planned_id,
    date,
    name: `Plan ${planned_id}`,
    amount: '-100.00',
    type: 'expense' as const,
    direction: 'out' as const,
    account_id: 1,
    account_name: 'Konto Testowe',
    category_name: 'Opłaty',
    can_post: true,
    frequency: 'monthly' as const,
    interval: 1,
    ...changes,
  };
}

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/payment-calendar',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('pl');
});

/** A month as the API answers it: two days, the first one today, nothing late. */
function month(year: number, number: number, changes: Partial<Month> = {}): Month {
  const at = (day: number) => `${year}-${String(number).padStart(2, '0')}-0${day}`;
  const day = (date: string, today: boolean) => ({
    date,
    weekday: 0,
    is_today: today,
    is_weekend: false,
    incoming: '0',
    outgoing: '-12.99',
    net: '-12.99',
    net_direction: 'out' as const,
    dots: ['flat' as const],
    more: 0,
    occurrences: [],
    charges: [
      {
        subscription_id: 3,
        name: 'Chmura na zdjęcia',
        amount: '-12.99',
        account_name: 'Konto Testowe',
        cadence_unit: 'month' as const,
        cadence_count: 1,
      },
    ],
    skipped: [],
  });
  return {
    year,
    month: number,
    today: at(1),
    previous: { year, month: number - 1 },
    next: { year, month: number + 1 },
    leading_blanks: 0,
    trailing_blanks: 5,
    total_in: '5400.00',
    total_out: '1830.00',
    total_net: '3570.00',
    overdue: [],
    days: [day(at(1), true), day(at(2), false)],
    ...changes,
  };
}

async function open(answers: Parameters<typeof mockFetch>[0]) {
  const sent = mockFetch({
    '/api/v1/accounts/': Response.json([]),
    '/api/v1/categories/options': Response.json([]),
    ...answers,
  });
  const pinia = createPinia();
  setActivePinia(pinia);
  useSessionStore().replace(session());
  const screen = mount(PaymentCalendarScreen, {
    attachTo: document.body,
    global: { plugins: [pinia, [Quasar, { plugins: { Notify } }]], stubs: { AppLink: true } },
  });
  await flushPromises();
  return { sent, screen };
}

function button(name: string): HTMLElement {
  const all = [...document.querySelectorAll<HTMLElement>('button')];
  const found = all.find((b) => (b.getAttribute('aria-label') ?? b.textContent).includes(name));
  if (found === undefined) throw new Error(`No button "${name}"`);
  return found;
}

test('the month opens on today, with the figures the API gave', async () => {
  const { screen } = await open({ [MONTH]: Response.json(month(2026, 9)) });
  expect(screen.text()).toContain('Wrzesień 2026');
  expect(screen.find('[data-kpi="in"]').text()).toBe('+5 400.00');
  expect(screen.find('[data-kpi="out"]').text()).toBe('-1 830.00');
  expect(screen.find('[data-kpi="net"]').text()).toBe('+3 570.00');
  expect(screen.find('[data-day="2026-09-01"]').text()).toContain('-12.99');
  expect(screen.find('.k-day-panel').text()).toContain('Chmura na zdjęcia');
  screen.unmount();
});

test('a month that cannot be read offers to try again', async () => {
  const { screen } = await open({
    [MONTH]: [refusal(500, 'internal_error'), Response.json(month(2026, 9))],
  });
  expect(screen.find('[data-day]').exists()).toBe(false);
  button('Spróbuj ponownie').click();
  await flushPromises();
  expect(screen.findAll('[data-day]')).toHaveLength(2);
  screen.unmount();
});

test('of two months asked for, the later answer is the one shown', async () => {
  let answerSlowly: (response: Response) => void = () => undefined;
  const slow = new Promise<Response>((resolve) => {
    answerSlowly = resolve;
  });
  const { screen } = await open({
    [MONTH]: [Response.json(month(2026, 9)), slow, Response.json(month(2026, 9))],
  });
  button('Następny miesiąc').click();
  button('Dziś').click();
  await flushPromises();
  answerSlowly(Response.json(month(2026, 10)));
  await flushPromises();
  expect(screen.text()).toContain('Wrzesień 2026');
  screen.unmount();
});

test('a double click posts everything due once', async () => {
  const { screen, sent } = await open({
    [MONTH]: Response.json(month(2026, 9)),
    [POST_DUE]: Response.json({ posted: 2 }),
  });
  const post = button('Zaksięguj wszystkie');
  post.click();
  post.click();
  await flushPromises();
  expect(sent.filter((one) => one.path === POST_DUE)).toHaveLength(1);
  screen.unmount();
});

test('a planned item and a charge say where from and how often', async () => {
  const base = month(2026, 9);
  const [first, second] = base.days;
  if (first === undefined || second === undefined) throw new Error('two days');
  const today = { ...first, occurrences: [occurrence(7, first.date)] };
  const { screen } = await open({
    [MONTH]: Response.json({ ...base, days: [today, second] }),
  });
  const panel = screen.find('.k-day-panel').text();
  expect(panel).toContain('Konto Testowe · Opłaty · miesięcznie');
  expect(panel).toContain('Konto Testowe · odnawia się co miesiąc');
  screen.unmount();
});

test('"Post this day" posts the day\'s due items and nothing else', async () => {
  const base = month(2026, 9);
  const [first, second] = base.days;
  if (first === undefined || second === undefined) throw new Error('two days');
  const today = {
    ...first,
    occurrences: [
      occurrence(7, first.date),
      occurrence(8, first.date, { can_post: false }),
      occurrence(9, first.date),
    ],
  };
  const { screen, sent } = await open({
    [MONTH]: Response.json({ ...base, days: [today, second] }),
    [POST]: Response.json({ posted: 2 }),
  });
  button('Zaksięguj ten dzień').click();
  await flushPromises();
  const posts = sent.filter((one) => one.path === POST);
  expect(posts).toHaveLength(1);
  const [one] = posts;
  if (one === undefined) throw new Error('posted');
  expect(JSON.parse(await bodyOf(one))).toEqual({
    occurrences: [
      { planned_id: 7, date: first.date },
      { planned_id: 9, date: first.date },
    ],
  });
  screen.unmount();
});

test('"Post this day" is off on a day with nothing due', async () => {
  const { screen } = await open({ [MONTH]: Response.json(month(2026, 9)) });
  expect(button('Zaksięguj ten dzień').hasAttribute('disabled')).toBe(true);
  screen.unmount();
});
