// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { connectApi } from '../src/api/client';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import HousekeepingScreen from '../src/screens/housekeeping/HousekeepingScreen.vue';
import { useSessionStore } from '../src/stores/session';
import { bodyOf, mockFetch, refusal, session } from './support';

const TRANSACTIONS = '/api/v1/housekeeping/transactions';
const CATEGORIES = '/api/v1/housekeeping/categories';
const PAYEES = '/api/v1/housekeeping/payees';
const RECENT = '/api/v1/payees/merges/recent';

const none = { total: 0, groups: [] };
const twice = {
  total: 1,
  groups: [
    {
      keeper_id: 4,
      account: 'Konto',
      currency: 'EUR',
      balance_change: '1234.50',
      balance_changes: ['1234.50'],
      items: [
        {
          id: 4,
          date: '2026-12-01',
          amount: '-1234.50',
          description: 'Pasibus',
          payee: 'Pasibus Rynek',
          category: 'Dom → Obiady',
        },
        {
          id: 9,
          date: '2026-12-02',
          amount: '-1234.50',
          description: '',
          payee: null,
          category: null,
        },
      ],
    },
  ],
};
const categories = {
  total: 240,
  groups: [
    {
      keeper_id: 1,
      shared_budget_months: 3,
      items: [
        { id: 1, label: 'Dom → Ogród', transaction_count: 2 },
        { id: 2, label: 'ogrod', transaction_count: 0 },
      ],
    },
  ],
};

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/housekeeping',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('en');
});

async function open(answers: Parameters<typeof mockFetch>[0] = {}) {
  const sent = mockFetch({
    [TRANSACTIONS]: Response.json(none),
    [CATEGORIES]: Response.json(none),
    [PAYEES]: Response.json({ ...none, proposals: [] }),
    [RECENT]: Response.json([]),
    ...answers,
  });
  const pinia = createPinia();
  setActivePinia(pinia);
  useSessionStore().replace(session());
  const screen = mount(HousekeepingScreen, {
    attachTo: document.body,
    global: { plugins: [pinia, [Quasar, { plugins: { Notify } }]] },
  });
  // Quasar adds `create` when it is installed.
  vi.spyOn(Notify, 'create').mockReturnValue(() => undefined);
  await flushPromises();
  return { sent, screen };
}

async function click(selector: string): Promise<void> {
  const found = document.querySelector<HTMLElement>(selector);
  if (found === null) throw new Error(`Nothing matches ${selector}`);
  found.click();
  await flushPromises();
}

/** What the toasts said. Quasar draws them outside this page. */
function toasts(): string {
  return vi
    .mocked(Notify.create)
    .mock.calls.map(([options]) => (typeof options === 'string' ? options : options.message))
    .join('|');
}

test('nothing found is said in each card', async () => {
  const { screen } = await open();
  expect(screen.text()).toContain('No duplicate transactions detected.');
  expect(screen.text()).toContain('No similar payees detected.');
  expect(screen.text()).toContain('No redundant categories detected.');
  expect(screen.text()).not.toContain('Recently merged');
  expect(screen.find('.q-badge').exists()).toBe(false);
  screen.unmount();
});

test('when one list does not load, trying again reads them all', async () => {
  const { screen } = await open({
    [PAYEES]: [refusal(500, 'internal_error'), Response.json({ ...none, proposals: [] })],
  });
  expect(screen.text()).not.toContain('Similar payees');
  await click('.spa-load-failed button');
  expect(screen.text()).toContain('Similar payees');
  screen.unmount();
});

test('money out has its sign and colour, and a missing description a dash', async () => {
  const { screen } = await open({ [TRANSACTIONS]: Response.json(twice) });
  expect(screen.findAll('.k-amount--out').map((cell) => cell.text())).toEqual([
    '-1,234.50',
    '-1,234.50',
  ]);
  expect(screen.findAll('.duplicate-text').map((cell) => cell.text())).toEqual([
    'PasibusKonto · Pasibus Rynek · Dom → Obiady',
    '—Konto',
  ]);
  await click('.merge-group .q-btn');
  expect(document.querySelector('.q-dialog')?.textContent).toContain(
    'These may be separate payments: please check them. ' +
      'The balance of “Konto” will change by +1,234.50 EUR.',
  );
  screen.unmount();
});

test('a second click while a merge runs sends nothing', async () => {
  let answer: (response: Response) => void = () => undefined;
  const slow = new Promise<Response>((resolve) => (answer = resolve));
  const { sent, screen } = await open({
    [TRANSACTIONS]: [Response.json(twice), Response.json(none)],
    [`${TRANSACTIONS}/merge`]: slow,
  });
  await click('.merge-group .q-btn');
  await click('.q-dialog .bg-negative');
  expect(screen.find('.merge-group .q-btn').attributes('disabled')).toBeDefined();
  await click('.merge-group .q-btn');
  answer(Response.json({ deleted: 1 }));
  await flushPromises();
  expect(sent.filter(({ method }) => method === 'POST')).toHaveLength(1);
  expect(toasts()).toContain('Removed 1 duplicate transaction(s).');
  expect(screen.text()).toContain('No duplicate transactions detected.');
  screen.unmount();
});

test('after a refusal the page says why and reads everything again', async () => {
  const gone = { message_key: 'errors.housekeeping.rows_gone' };
  const { screen } = await open({
    [TRANSACTIONS]: [Response.json(twice), Response.json(none)],
    [`${TRANSACTIONS}/merge`]: refusal(404, 'not_found', gone),
  });
  await click('.merge-group .q-btn');
  await click('.q-dialog .bg-negative');
  expect(toasts()).toContain('nothing was merged');
  expect(screen.text()).toContain('No duplicate transactions detected.');
  screen.unmount();
});

test('payees are read again when one of them is gone', async () => {
  const items = [
    { id: 1, name: 'Lidl', transaction_count: 2 },
    { id: 2, name: 'LIDL', transaction_count: 0 },
  ];
  const alike = { total: 1, groups: [{ keeper_id: 1, items }], proposals: [] };
  const gone = { message_key: 'errors.housekeeping.rows_gone' };
  const { screen } = await open({
    [PAYEES]: [Response.json(alike), Response.json({ ...none, proposals: [] })],
    '/api/v1/payees/merge': refusal(404, 'not_found', gone),
  });
  await click('[data-merge-suggestion] .bg-primary');
  await click('.q-dialog .bg-negative');
  expect(toasts()).toContain('nothing was merged');
  expect(screen.find('[data-merge-suggestion]').exists()).toBe(false);
  screen.unmount();
});

test('the question tells about shared budgets, and the card what it leaves out', async () => {
  const { screen } = await open({ [CATEGORIES]: Response.json(categories) });
  expect(screen.text()).toContain('To check: 240');
  expect(screen.text()).toContain('Showing 1 of 240.');
  await click('.merge-group .q-btn');
  expect(document.querySelector('.q-dialog')?.textContent).toContain(
    'In 3 month(s) more than one of them has a budget.',
  );
  screen.unmount();
});

test('a merge that cannot be undone any more leaves the list', async () => {
  const merge = {
    id: 5,
    keeper_id: 1,
    keeper_name: 'Rossmann',
    merged_name: 'Rossmann 13',
    score: 0.955,
    merged_at: '2026-12-20T23:30:00Z',
  };
  const late = { message_key: 'errors.payee.merge_not_found' };
  const { screen } = await open({
    [RECENT]: [Response.json([merge]), Response.json([])],
    '/api/v1/payees/merges/5/undo': refusal(404, 'not_found', late),
  });
  expect(screen.text()).toContain('Rossmann 13 → Rossmann (96%)');
  await click('[data-recent-merges] .q-btn');
  expect(toasts()).toContain('This merge can no longer be undone.');
  expect(screen.text()).not.toContain('Recently merged');
  screen.unmount();
});

test('a row left out is not merged, and the question counts only the others', async () => {
  const entry = { date: '2026-12-01', amount: '-20.00', description: 'Kino', payee: null };
  const thrice = {
    total: 1,
    groups: [
      {
        keeper_id: 4,
        account: 'Konto',
        currency: 'PLN',
        balance_change: '40.00',
        balance_changes: ['20.00', '40.00'],
        items: [4, 5, 6].map((id) => ({ ...entry, id, category: null })),
      },
    ],
  };
  const { sent, screen } = await open({
    [TRANSACTIONS]: [Response.json(thrice), Response.json(none)],
    [`${TRANSACTIONS}/merge`]: Response.json({ deleted: 1 }),
  });
  expect(screen.text()).toContain('Kept');
  const boxes = screen.findAll('.merge-group .q-checkbox');
  expect(boxes.map((box) => box.attributes('aria-label'))).toEqual([
    'Merge “#5 · 2026-12-01 · Kino” into the kept one',
    'Merge “#6 · 2026-12-01 · Kino” into the kept one',
  ]);
  await boxes[1]?.trigger('click');
  await flushPromises();
  await click('.merge-group .q-btn');
  expect(document.querySelector('.q-dialog')?.textContent).toContain(
    'The balance of “Konto” will change by +20.00 PLN. This will remove 1 row(s)',
  );
  await click('.q-dialog .bg-negative');
  await flushPromises();
  const merge = sent.find(({ method }) => method === 'POST');
  if (merge === undefined) throw new Error('Nothing was merged');
  expect(JSON.parse(await bodyOf(merge))).toEqual({ keep_id: 4, merge_ids: [5] });
  screen.unmount();
});

test('with every row left out there is nothing to merge', async () => {
  const { screen } = await open({ [TRANSACTIONS]: Response.json(twice) });
  await click('.merge-group .q-checkbox');
  await flushPromises();
  expect(screen.find('.merge-group .q-btn').attributes('disabled')).toBeDefined();
  screen.unmount();
});
