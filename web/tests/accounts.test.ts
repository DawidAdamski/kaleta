// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { nextTick } from 'vue';
import { connectApi } from '../src/api/client';
import type { Session } from '../src/api/session';
import InstitutionAvatar from '../src/components/InstitutionAvatar.vue';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import AccountsScreen from '../src/screens/accounts/AccountsScreen.vue';
import type { Account, Institution } from '../src/screens/accounts/accountGroups';
import { useSessionStore } from '../src/stores/session';
import { mockFetch, refusal, session } from './support';

const ACCOUNTS = '/api/v1/accounts/';
const INSTITUTIONS = '/api/v1/institutions/';
const SESSION = '/api/v1/session';
const DAY = '2026-01-02T10:00:00Z';

function account(id: number, changes: Partial<Account> = {}): Account {
  return {
    id,
    name: `Konto ${id}`,
    type: 'checking',
    currency: 'PLN',
    balance: '1000.00',
    institution_id: null,
    created_at: DAY,
    updated_at: DAY,
    ...changes,
  };
}

function institution(id: number, name: string, changes: Partial<Institution> = {}): Institution {
  return {
    id,
    name,
    type: 'bank',
    color: null,
    website: null,
    description: null,
    has_logo: false,
    created_at: DAY,
    updated_at: DAY,
    ...changes,
  };
}

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/accounts',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('pl');
});

interface Write {
  readonly method: string;
  readonly body: unknown;
}

/** What the page writes from now on, with the body, which `mockFetch` leaves out. */
function writes(): Write[] {
  const sent: Write[] = [];
  const answer = globalThis.fetch;
  vi.stubGlobal('fetch', async (request: Request) => {
    if (request.method !== 'GET') {
      const text = await request.clone().text();
      sent.push({ method: request.method, body: text === '' ? null : JSON.parse(text) });
    }
    return answer(request);
  });
  return sent;
}

async function open(answers: Parameters<typeof mockFetch>[0], look: Partial<Session> = {}) {
  mockFetch({
    [INSTITUTIONS]: Response.json([]),
    [SESSION]: new Response(null, { status: 204 }),
    ...answers,
  });
  const sent = writes();
  const pinia = createPinia();
  setActivePinia(pinia);
  useSessionStore().replace(session(look));
  const screen = mount(AccountsScreen, {
    attachTo: document.body,
    global: { plugins: [pinia, [Quasar, { plugins: { Notify } }]] },
  });
  await flushPromises();
  return { sent, screen, folds: () => screen.findAll('.account-group') };
}

async function click(name: string): Promise<void> {
  const all = [...document.querySelectorAll<HTMLElement>('button')];
  const found = all.findLast((b) => (b.getAttribute('aria-label') ?? b.textContent).endsWith(name));
  if (found === undefined) throw new Error(`No button "${name}"`);
  found.click();
  await flushPromises();
}

async function fill(label: string, value: string): Promise<void> {
  const input = document.querySelector<HTMLInputElement>(`[aria-label="${label}"]`);
  if (input === null) throw new Error(`No field "${label}"`);
  input.value = value;
  input.dispatchEvent(new Event('input'));
  await flushPromises();
}

async function submit(): Promise<void> {
  document.querySelector('form')?.dispatchEvent(new Event('submit', { cancelable: true }));
  await flushPromises();
}

test.each([
  ['1000,00', undefined],
  ['1 000', undefined],
  ['', undefined],
  ['900,5', '900.5'],
  ['12 50', '12 50'],
])('after typing the balance %j the edit sends %j', async (typed, balance) => {
  const { sent, screen } = await open({
    [ACCOUNTS]: Response.json([account(5)]),
    [`${ACCOUNTS}5`]: Response.json(account(5)),
  });
  await click('Edytuj');
  await fill('Saldo', typed);
  await submit();
  const put = sent.find((request) => request.method === 'PUT');
  expect(put?.body).toEqual({
    name: 'Konto 5',
    type: 'checking',
    currency: 'PLN',
    institution_id: null,
    ...(balance === undefined ? {} : { balance }),
  });
  screen.unmount();
});

test('a new account goes out with its balance, once for a held Enter', async () => {
  const { sent, screen } = await open({ [ACCOUNTS]: Response.json([]) });
  expect(screen.text()).toContain('Brak kont.');
  await click('Dodaj konto');
  await fill('Nazwa *', 'Portfel');
  await fill('Saldo', '1.234,50');
  const form = document.querySelector('form');
  for (let i = 0; i < 3; i += 1) form?.dispatchEvent(new Event('submit', { cancelable: true }));
  await flushPromises();
  expect(sent.filter((r) => r.method === 'POST').map((r) => r.body)).toEqual([
    {
      name: 'Portfel',
      type: 'checking',
      currency: 'PLN',
      balance: '1234.50',
      institution_id: null,
    },
  ]);
  screen.unmount();
});

test('a refused balance is shown at its field, and the dialog stays', async () => {
  const number = { message_key: 'errors.field.number', params: {}, field: 'balance' };
  const { screen } = await open({
    [ACCOUNTS]: [Response.json([]), refusal(422, 'validation_error', number)],
  });
  await click('Dodaj konto');
  await submit();
  expect(document.querySelector('.q-field--error [role="alert"]')?.textContent).toBe(
    'Wpisz liczbę, na przykład 1234,56.',
  );
  expect(document.querySelector('.q-notification')).toBeNull();
  screen.unmount();
});

test('a currency that the form does not offer survives an edit', async () => {
  const { sent, screen } = await open({
    [ACCOUNTS]: Response.json([account(5, { currency: 'AUD' })]),
    [`${ACCOUNTS}5`]: Response.json(account(5)),
  });
  await click('Edytuj');
  expect(document.querySelector('.q-dialog')?.textContent).toContain('AUD');
  await submit();
  expect(sent.find((r) => r.method === 'PUT')?.body).toMatchObject({ currency: 'AUD' });
  screen.unmount();
});

test('an account that was deleted meanwhile closes the form and is read again', async () => {
  const { screen } = await open({
    [ACCOUNTS]: [Response.json([account(5)]), Response.json([account(6)])],
    [`${ACCOUNTS}5`]: refusal(404, 'not_found', { message_key: 'errors.account.not_found' }),
  });
  await click('Edytuj');
  await submit();
  await vi.waitFor(() => expect(document.querySelector('form')).toBeNull());
  expect(screen.text()).toContain('Konto 6');
  expect(screen.text()).not.toContain('Konto 5');
  screen.unmount();
});

test('a double click on "Delete" deletes once', async () => {
  const { sent, screen } = await open({
    [ACCOUNTS]: Response.json([account(5)]),
    [`${ACCOUNTS}5`]: new Response(null, { status: 204 }),
  });
  await click('Usuń');
  expect(document.querySelector('.q-dialog')?.textContent).toContain(
    'Usunąć konto "Konto 5"? Wszystkie jego transakcje zostaną trwale usunięte.',
  );
  const button = document.querySelector<HTMLElement>('.q-dialog button.bg-negative');
  button?.click();
  // The dialog is on its way out, and its button still takes the second click.
  await nextTick();
  button?.click();
  await flushPromises();
  expect(sent.map((request) => request.method)).toEqual(['DELETE']);
  screen.unmount();
});

test('groups are in the order of the alphabet, accounts in the order of the API', async () => {
  const { screen, folds } = await open(
    {
      [ACCOUNTS]: Response.json([
        account(3, { institution_id: 1 }),
        account(1),
        account(2, { institution_id: 1, type: 'cash' }),
        account(4, { institution_id: 2 }),
      ]),
      [INSTITUTIONS]: Response.json([institution(1, 'Żubr'), institution(2, 'Ćma')]),
    },
    { accounts_group_by: 'institution' },
  );
  const names = folds().map((fold) => fold.text().match(/Konto \d/g));
  // Brak instytucji, Ćma, Żubr.
  expect(names).toEqual([['Konto 1'], ['Konto 4'], ['Konto 3', 'Konto 2']]);
  screen.unmount();
});

test('folds and grouping are kept under ids, one write after another', async () => {
  const { sent, screen, folds } = await open(
    {
      [ACCOUNTS]: Response.json([account(1, { type: 'cash', institution_id: 12 })]),
      [INSTITUTIONS]: Response.json([institution(12, 'Bank')]),
    },
    { accounts_collapsed: ['type:savings'] },
  );
  await folds()[0]?.get('.q-item').trigger('click');
  await click('Instytucja');
  await folds()[0]?.get('.q-item').trigger('click');
  await flushPromises();
  expect(sent.filter((r) => r.method === 'PATCH').map((r) => r.body)).toEqual([
    { accounts_collapsed: ['type:savings', 'type:cash'] },
    { accounts_group_by: 'institution' },
    { accounts_collapsed: ['type:savings', 'type:cash', 'institution:12'] },
  ]);
  screen.unmount();
});

test('nothing is shown until both lists are there, and a failure offers to try again', async () => {
  const { screen } = await open({
    [ACCOUNTS]: Response.json([account(1)]),
    [INSTITUTIONS]: [refusal(500, 'internal_error'), Response.json([])],
  });
  expect(screen.text()).not.toContain('Konto 1');
  await click('Spróbuj ponownie');
  expect(screen.text()).toContain('Konto 1');
  screen.unmount();
});

test('a logo is an img over the letter, and goes away when it cannot be loaded', async () => {
  const avatar = mount(InstitutionAvatar, {
    props: { institution: institution(7, 'łąka', { has_logo: true }) },
  });
  expect(avatar.text()).toBe('Ł');
  const src = avatar.get('img').attributes('src');
  expect(src).toBe('/api/v1/institutions/7/logo?v=2026-01-02T10%3A00%3A00Z');
  await avatar.get('img').trigger('error');
  expect(avatar.find('img').exists()).toBe(false);
  await avatar.setProps({ institution: institution(7, 'łąka') });
  expect([avatar.find('img').exists(), avatar.text()]).toEqual([false, 'Ł']);
});
