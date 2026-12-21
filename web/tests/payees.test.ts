// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { connectApi } from '../src/api/client';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import PayeesScreen from '../src/screens/payees/PayeesScreen.vue';
import { useSessionStore } from '../src/stores/session';
import { mockFetch, refusal, session } from './support';

const PAYEES = '/api/v1/payees/';
const LOOK_ALIKES = '/api/v1/payees/look-alikes';
const MERGE = '/api/v1/payees/merge';

function payee(id: number, name: string, changes: object = {}) {
  const contact = { website: null, address: null, city: null, country: null, email: null };
  const identities = [{ id: id * 10, payee_id: id, pattern: name, case_sensitive: false }];
  return {
    id,
    name,
    ...contact,
    phone: null,
    notes: null,
    transaction_count: id,
    identities,
    ...changes,
  };
}

const biedronka = payee(1, 'Biedronka');
const lidl = payee(2, 'LIDL SP. Z O.O.');
const zabka = payee(3, 'Żabka');
const all = [biedronka, lidl, zabka];
const group = {
  keeper_id: 2,
  items: [
    { id: 1, name: 'Biedronka', transaction_count: 1 },
    { id: 2, name: 'LIDL SP. Z O.O.', transaction_count: 2 },
  ],
};

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/payees',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('pl');
});

async function open(answers: Parameters<typeof mockFetch>[0]) {
  const sent = mockFetch({
    [PAYEES]: Response.json(all),
    [LOOK_ALIKES]: Response.json([]),
    ...answers,
  });
  const pinia = createPinia();
  setActivePinia(pinia);
  useSessionStore().replace(session());
  const screen = mount(PayeesScreen, {
    attachTo: document.body,
    global: { plugins: [pinia, [Quasar, { plugins: { Notify } }]] },
  });
  await flushPromises();
  return { sent, screen };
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

async function type(label: string, text: string): Promise<void> {
  const field = find(`input[aria-label="${label}"]`) as HTMLInputElement;
  field.value = text;
  field.dispatchEvent(new Event('input'));
  await flushPromises();
}

async function submit(): Promise<void> {
  find('form').dispatchEvent(new Event('submit', { cancelable: true }));
  await flushPromises();
}

function names(): string[] {
  return [...document.querySelectorAll('tbody tr td:nth-child(2)')].map((cell) => cell.textContent);
}

function toasts(): string[] {
  return [...document.querySelectorAll('.q-notification')].map((toast) => toast.textContent);
}

test('a click on the heading sorts, the next one turns it around', async () => {
  const { screen } = await open({});
  expect(names()).toEqual(['Biedronka', 'LIDL SP. Z O.O.', 'Żabka']);
  await click('th.sortable');
  await click('th.sortable');
  expect(find('th.sortable').getAttribute('aria-sort')).toBe('descending');
  expect(names()).toEqual(['Żabka', 'LIDL SP. Z O.O.', 'Biedronka']);
  screen.unmount();
});

test('a selected payee that is gone after a reload does not count', async () => {
  const { screen } = await open({
    [PAYEES]: [Response.json(all), Response.json([biedronka, lidl])],
    [`${PAYEES}3`]: new Response(null, { status: 204 }),
  });
  for (const row of [0, 1, 2]) await click('tbody .q-checkbox', row);
  expect(screen.text()).toContain('Wybrano: 3');
  await click('tbody button[aria-label="Usuń"]', 2);
  await click('.q-dialog .bg-negative');
  expect(screen.text()).toContain('Wybrano: 2');
  expect(find('.q-table__bottom').textContent).toBe('Zaznaczone pozycje: 2.');
  screen.unmount();
});

test('the table waits for the look-alikes, but not when they cannot be read', async () => {
  let answer: (response: Response) => void = () => undefined;
  const slow = new Promise<Response>((resolve) => (answer = resolve));
  const { screen } = await open({ [LOOK_ALIKES]: slow });
  expect(screen.text()).not.toContain('Żabka');
  answer(refusal(500, 'internal_error'));
  await flushPromises();
  expect(screen.text()).toContain('Żabka');
  screen.unmount();
});

test('a spelling that is taken is explained in the editor, which stays open', async () => {
  const taken = {
    message_key: 'errors.payee.identity_taken',
    params: { pattern: 'żabka', owner: 'Żabka' },
    field: 'pattern',
  };
  const { sent, screen } = await open({
    [`${PAYEES}1/identities`]: refusal(409, 'conflict', taken),
  });
  await click('[data-identities-toggle]');
  await click('[data-identity-add]');
  await type('Pisownia z wyciągu bankowego', 'żabka');
  await submit();
  expect(find('.q-popup-edit [role="alert"]').textContent).toBe(
    '„żabka” jest już wariantem nazwy odbiorcy „Żabka”',
  );
  expect(toasts()).toEqual([]);
  expect(sent.at(-1)?.method).toBe('POST');
  screen.unmount();
});

test('an unchanged spelling is not sent', async () => {
  const { sent, screen } = await open({});
  await click('[data-identities-toggle]');
  await click('[data-identity-pattern]');
  await submit();
  await vi.waitFor(() => expect(document.querySelector('.q-popup-edit')).toBeNull());
  expect(sent.every((request) => request.method === 'GET')).toBe(true);
  screen.unmount();
});

test('the last spelling asks about the payee instead of showing an error', async () => {
  const { screen } = await open({
    [`${PAYEES}1/identities/10`]: refusal(409, 'last_identity', {
      message_key: 'errors.payee.last_identity',
    }),
  });
  await click('[data-identities-toggle]');
  await click('[data-identity-delete]');
  expect(find('.q-dialog').textContent).toContain('„Biedronka” nie ma innego wariantu nazwy.');
  expect(toasts()).toEqual([]);
  screen.unmount();
});

test('a refusal in the folded contact details unfolds them', async () => {
  const long = {
    message_key: 'errors.field.too_long',
    params: { max_length: '50' },
    field: 'phone',
  };
  const { screen } = await open({ [`${PAYEES}1`]: refusal(422, 'validation_error', long) });
  await click('tbody button[aria-label="Edytuj"]');
  const header = find('.q-expansion-item [aria-expanded]');
  expect(header.getAttribute('aria-expanded')).toBe('false');
  await submit();
  expect(header.getAttribute('aria-expanded')).toBe('true');
  expect(find('.q-field--error [role="alert"]').textContent).toBe('Najwyżej 50 znaków.');
  screen.unmount();
});

test('a new name that is taken is explained at the suggestion it was typed in', async () => {
  const other = {
    keeper_id: 3,
    items: [{ id: 3, name: 'Żabka', transaction_count: 3 }, group.items[0]],
  };
  const taken = {
    message_key: 'errors.payee.name_exists',
    params: { name: 'Lidl' },
    field: 'new_name',
  };
  const { screen } = await open({
    [LOOK_ALIKES]: Response.json([group, other]),
    [MERGE]: refusal(409, 'conflict', taken),
  });
  await click('[data-merge-suggestion] button.bg-primary');
  await click('.q-dialog .bg-negative');
  expect(document.querySelectorAll('.q-field--error')).toHaveLength(1);
  expect(find('[data-merge-suggestion]').textContent).toContain(
    'Odbiorca o nazwie „Lidl” już istnieje',
  );
  screen.unmount();
});

test('long notes are cut in the list, and say so', async () => {
  const { screen } = await open({
    [PAYEES]: Response.json([payee(1, 'Biedronka', { notes: 'x'.repeat(81) })]),
  });
  expect(find('tbody td:nth-child(5)').textContent).toBe(`${'x'.repeat(80)}…`);
  screen.unmount();
});

test('the table sorts by the Polish alphabet', async () => {
  const cukiernia = { ...biedronka, id: 11, name: 'Cukiernia' };
  const cwiartka = { ...biedronka, id: 12, name: 'Ćwiartka' };
  const zoo = { ...biedronka, id: 13, name: 'Zoo' };
  const { screen } = await open({
    [PAYEES]: Response.json([zoo, zabka, cwiartka, lidl, cukiernia]),
  });
  await click('th.sortable');
  expect(names()).toEqual(['Cukiernia', 'Ćwiartka', 'LIDL SP. Z O.O.', 'Zoo', 'Żabka']);
  screen.unmount();
});
