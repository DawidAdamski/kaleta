// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { connectApi } from '../src/api/client';
import CategoryPicker from '../src/components/CategoryPicker.vue';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import PayeeField from '../src/screens/transactions/PayeeField.vue';
import TransactionForm from '../src/screens/transactions/TransactionForm.vue';
import { bodyOf, mockFetch, refusal, session, type SentRequest } from './support';

const ACCOUNTS = '/api/v1/accounts/';
const CATEGORIES = '/api/v1/categories/options';
const TAGS = '/api/v1/tags/';
const PAYEES = '/api/v1/payees/';
const DEFAULTS = '/api/v1/session/new-transaction';
const CREATE = '/api/v1/transactions/';
const TRANSFERS = '/api/v1/transactions/transfers';
const QUOTE = '/api/v1/transactions/transfers/quote';
const ROW = '/api/v1/transactions/12';
const LAST_USED = '/api/v1/payees/4/last-used';
const RULES = '/api/v1/categorisation-rules/';
const BALANCE = '/api/v1/transactions/split-balance';

function account(id: number, name: string, currency: string) {
  return { id, name, currency, type: 'checking', balance: '0.00', created_at: '', updated_at: '' };
}

const lists = {
  [ACCOUNTS]: Response.json([
    account(1, 'mKonto', 'PLN'),
    account(2, 'Konto walutowe', 'EUR'),
    account(3, 'Oszczędności', 'PLN'),
  ]),
  [CATEGORIES]: Response.json([
    { id: 5, label: 'Zakupy → Żywność', type: 'expense' },
    { id: 6, label: 'Chemia', type: 'expense' },
    { id: 7, label: 'Wynagrodzenie', type: 'income' },
  ]),
  [TAGS]: Response.json([{ id: 9, name: 'Karta', color: null, icon: null, description: null }]),
  [PAYEES]: Response.json([{ id: 4, name: 'Biedronka' }]),
};

const defaults = Response.json({ account_id: 1, date: '2026-07-05' });
const remembered = new Response(null, { status: 204 });

function row(changes: object = {}) {
  return {
    id: 12,
    account_id: 1,
    category_id: 6,
    payee_id: 4,
    payee_name: 'Biedronka',
    amount: '45.99',
    type: 'expense',
    date: '2026-11-03',
    description: 'LIDL WARSZAWA',
    notes: null,
    is_internal_transfer: false,
    is_split: false,
    splits: [],
    tags: [{ id: 9, name: 'Karta', color: null, icon: null }],
    created_at: '2026-11-03T10:00:00Z',
    updated_at: '2026-11-03T10:00:00Z',
    ...changes,
  };
}

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/transactions',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('pl');
});

let form: VueWrapper | undefined;
afterEach(() => {
  form?.unmount();
  form = undefined;
});

async function open(
  answers: Parameters<typeof mockFetch>[0],
  props: Record<string, unknown> = {},
): Promise<SentRequest[]> {
  const sent = mockFetch({
    ...lists,
    [DEFAULTS]: [defaults, remembered],
    [BALANCE]: Response.json({ remaining: '0.00', balanced: true, last_line: null }),
    ...answers,
  });
  const pinia = createPinia();
  setActivePinia(pinia);
  form = mount(TransactionForm, {
    props,
    attachTo: document.body,
    global: { plugins: [pinia, [Quasar, { plugins: { Notify } }]] },
  });
  await vi.waitFor(() => expect(document.querySelector('form')).not.toBeNull());
  await flushPromises();
  return sent;
}

function find(selector: string): HTMLElement {
  const found = document.querySelector<HTMLElement>(selector);
  if (found === null) throw new Error(`Nothing matches ${selector}`);
  return found;
}

function field(label: string): HTMLInputElement {
  return find(`form input[aria-label="${label}"]`) as HTMLInputElement;
}

async function type(label: string, value: string): Promise<void> {
  const input = field(label);
  input.value = value;
  input.dispatchEvent(new Event('input'));
  await flushPromises();
}

async function submit(): Promise<void> {
  find('form').dispatchEvent(new Event('submit', { cancelable: true }));
  await flushPromises();
}

async function pickCategory(id: number): Promise<void> {
  form?.findComponent(CategoryPicker).vm.$emit('update:modelValue', id);
  await flushPromises();
}

async function pickPayee(): Promise<void> {
  const payee = form?.findComponent(PayeeField);
  payee?.vm.$emit('update:modelValue', { id: 4, name: 'Biedronka' });
  payee?.vm.$emit('picked', { id: 4, name: 'Biedronka' });
  await flushPromises();
}

function writes(sent: SentRequest[], method: string, path: string): SentRequest[] {
  return sent.filter((request) => request.method === method && request.path === path);
}

async function sentBody(sent: SentRequest[], method: string, path: string): Promise<unknown> {
  const [request] = writes(sent, method, path);
  if (request === undefined) throw new Error(`No ${method} ${path}`);
  return JSON.parse(await bodyOf(request)) as unknown;
}

test('an expense is saved once, and the next one starts on its account and date', async () => {
  let answer: (response: Response) => void = () => undefined;
  const slow = new Promise<Response>((resolve) => (answer = resolve));
  const sent = await open({ [CREATE]: slow });
  expect(field('Data').value).toBe('2026-07-05');
  await type('Kwota', '45,50');
  await pickCategory(5);
  await submit();
  await submit();
  answer(Response.json(row({ id: 11 }), { status: 201 }));
  await vi.waitFor(() => expect(document.querySelector('form')).toBeNull());
  expect(writes(sent, 'POST', CREATE)).toHaveLength(1);
  expect(await sentBody(sent, 'POST', CREATE)).toMatchObject({
    account_id: 1,
    type: 'expense',
    amount: '45.50',
    date: '2026-07-05',
    category_id: 5,
    is_split: false,
  });
  expect(await sentBody(sent, 'PUT', DEFAULTS)).toEqual({ account_id: 1, date: '2026-07-05' });
  expect(form?.emitted('saved')).toEqual([[[11]]]);
  expect(form?.emitted('closed')).toHaveLength(1);
});

test('Ctrl+Enter saves and keeps the form open for the next receipt', async () => {
  const sent = await open({ [CREATE]: Response.json(row({ id: 11 }), { status: 201 }) });
  await type('Kwota', '12');
  await pickCategory(5);
  field('Kwota').dispatchEvent(
    new KeyboardEvent('keydown', { key: 'Enter', ctrlKey: true, bubbles: true }),
  );
  await vi.waitFor(() => expect(writes(sent, 'PUT', DEFAULTS)).toHaveLength(1));
  await flushPromises();
  expect(document.querySelector('form')).not.toBeNull();
  expect(field('Kwota').value).toBe('');
  expect(field('Data').value).toBe('2026-07-05');
  expect(form?.emitted('saved')).toEqual([[[11]]]);
  expect(form?.emitted('closed')).toBeUndefined();
});

test('a payee fills only the fields still empty, from its booking of the same type', async () => {
  const sent = await open({ [LAST_USED]: Response.json({ category_id: 5, tag_ids: [9] }) });
  const notify = vi.spyOn(Notify, 'create');
  await pickCategory(6);
  await pickPayee();
  const [asked] = sent.filter((request) => request.path === LAST_USED);
  expect(asked).toBeDefined();
  expect(field('Kategoria').value).toBe('Chemia');
  expect(find('form .q-chip').textContent).toContain('Karta');
  expect(notify).toHaveBeenCalledWith(
    expect.objectContaining({ message: expect.stringContaining('Biedronka') as unknown }),
  );
});

test('a payee booked never before fills nothing and says nothing', async () => {
  await open({ [LAST_USED]: refusal(404, 'not_found') });
  const notify = vi.spyOn(Notify, 'create');
  await pickPayee();
  expect(notify).not.toHaveBeenCalled();
});

test('between two currencies the server works out what arrives', async () => {
  const sent = await open({
    [QUOTE]: Response.json({ amount: '100.00', exchange_rate: '0.231500', to_amount: '23.15' }),
    [TRANSFERS]: Response.json(
      { outgoing: row({ id: 21 }), incoming: row({ id: 22 }) },
      { status: 201 },
    ),
  });
  const kind = form?.findAllComponents({ name: 'QSelect' })[0];
  kind?.vm.$emit('update:modelValue', 'transfer');
  await flushPromises();
  const target = form?.findAllComponents({ name: 'QSelect' })[2];
  target?.vm.$emit('update:modelValue', 2);
  await flushPromises();
  await type('Kwota', '100');
  await type('1 PLN = ? EUR', '0,2315');
  await vi.waitFor(() => expect(field('Kwota w EUR').value).toBe('23,15'), { timeout: 2000 });
  const [asked] = sent.filter((request) => request.path === QUOTE);
  expect(asked).toBeDefined();
  await submit();
  expect(await sentBody(sent, 'POST', TRANSFERS)).toMatchObject({
    from_account_id: 1,
    to_account_id: 2,
    amount: '100',
    exchange_rate: '0.2315',
    to_amount: '23.15',
  });
  expect(form?.emitted('saved')).toEqual([[[21, 22]]]);
});

test('Tab on the last amount of a split adds a line', async () => {
  await open({});
  find('form [role="switch"]').click();
  await flushPromises();
  expect(document.querySelectorAll('.split-line')).toHaveLength(2);
  const amounts = document.querySelectorAll<HTMLInputElement>('.split-amount input');
  amounts[1]?.dispatchEvent(new KeyboardEvent('keydown', { key: 'Tab', bubbles: true }));
  await flushPromises();
  expect(document.querySelectorAll('.split-line')).toHaveLength(3);
  amounts[0]?.dispatchEvent(new KeyboardEvent('keydown', { key: 'Tab', bubbles: true }));
  await flushPromises();
  expect(document.querySelectorAll('.split-line')).toHaveLength(3);
});

test('an edit keeps the tags, sends no amount it did not change, and offers a rule', async () => {
  const suggestion = {
    pattern: 'Biedronka',
    category_id: 5,
    category_name: 'Żywność',
    match_count: 4,
  };
  const sent = await open(
    {
      [ROW]: [Response.json(row()), Response.json({ ...row(), rule_suggestion: suggestion })],
      [RULES]: Response.json({}, { status: 201 }),
    },
    { transactionId: 12 },
  );
  await pickCategory(5);
  await submit();
  const body = await sentBody(sent, 'PUT', ROW);
  expect(body).toMatchObject({
    tag_ids: [9],
    category_id: 5,
    payee_id: 4,
    expected_updated_at: '2026-11-03T10:00:00Z',
  });
  expect(body).not.toHaveProperty('amount');
  expect(form?.emitted('saved')).toEqual([[[12]]]);
  await vi.waitFor(() => expect(document.body.textContent).toContain('Utwórz regułę'));
  const create = [...document.querySelectorAll('button')].find((button) =>
    button.textContent.includes('Utwórz regułę'),
  );
  create?.click();
  await flushPromises();
  expect(await sentBody(sent, 'POST', RULES)).toMatchObject({
    pattern: 'Biedronka',
    category_id: 5,
  });
  await vi.waitFor(() => expect(form?.emitted('closed')).toHaveLength(1));
});

test('a save over a newer change says who made it, and the form stays', async () => {
  const stale = refusal(409, 'stale_write', {
    message_key: 'errors.transaction.stale_write_by_member',
    params: { changed_by: 'Ewa', changed_at: '2026-11-03T10:05:00Z' },
  });
  await open({ [ROW]: [Response.json(row()), stale] }, { transactionId: 12 });
  const notify = vi.spyOn(Notify, 'create');
  await submit();
  expect(find('[data-testid="stale-write"]').textContent).toContain('Ewa');
  expect(document.querySelector('form')).not.toBeNull();
  expect(notify).not.toHaveBeenCalled();
});

test('a row that is gone closes the form, and the ledger is read again', async () => {
  await open({ [ROW]: [Response.json(row()), refusal(404, 'not_found')] }, { transactionId: 12 });
  await submit();
  await vi.waitFor(() => expect(document.querySelector('form')).toBeNull());
  expect(form?.emitted('saved')).toEqual([[[]]]);
});

test('a refusal stands at its field', async () => {
  await open({
    [CREATE]: refusal(422, 'validation_error', {
      message_key: 'errors.transaction.amount_positive',
      field: 'amount',
    }),
  });
  const notify = vi.spyOn(Notify, 'create');
  await type('Kwota', '0');
  await pickCategory(5);
  await submit();
  expect(find('form [role="alert"]').textContent).toContain('Kwota musi być większa od zera.');
  expect(notify).not.toHaveBeenCalled();
  expect(form?.emitted('saved')).toBeUndefined();
});

test('an upcoming planned row is added from its plan, on its date', async () => {
  const plan = {
    id: 3,
    name: 'Czynsz',
    amount: '1800.00',
    type: 'expense',
    account_id: 3,
    target_account_id: null,
    category_id: 6,
    description: null,
    payee_id: null,
    frequency: 'monthly',
    interval: 1,
    start_date: '2026-01-10',
    end_date: null,
    is_active: true,
    created_at: '',
    updated_at: '',
  };
  const sent = await open(
    {
      '/api/v1/planned-transactions/3': Response.json(plan),
      [CREATE]: Response.json(row({ id: 31 }), { status: 201 }),
    },
    { plannedKey: 'planned:3:2026-12-10' },
  );
  expect(field('Data').value).toBe('2026-12-10');
  await submit();
  expect(await sentBody(sent, 'POST', CREATE)).toMatchObject({
    account_id: 3,
    amount: '1800.00',
    category_id: 6,
    description: 'Czynsz',
    date: '2026-12-10',
    planned_transaction_id: 3,
  });
});

function saveButton(): HTMLButtonElement {
  return find('form button[type="submit"]') as HTMLButtonElement;
}

test('the server says what the split lines leave, and fills the last one', async () => {
  const left = { remaining: '14.50', balanced: false, last_line: '34.50' };
  const even = { remaining: '0.00', balanced: true, last_line: null };
  const whole = { remaining: '214.50', balanced: false, last_line: null };
  const sent = await open({
    [BALANCE]: [Response.json(whole), Response.json(left), Response.json(even)],
  });
  await type('Kwota', '214,50');
  find('form [role="switch"]').click();
  // The switch asks on its own; let that answer come first, however slow the run.
  await vi.waitFor(() => expect(writes(sent, 'POST', BALANCE)).toHaveLength(1));
  await vi.waitFor(() =>
    expect(find('[data-testid="split-balance"]').textContent).toContain('214.50'),
  );
  const [first, last] = document.querySelectorAll<HTMLInputElement>('.split-amount input');
  if (first === undefined || last === undefined) throw new Error('No split lines');
  first.value = '180';
  first.dispatchEvent(new Event('input'));
  last.value = '20';
  last.dispatchEvent(new Event('input'));
  await vi.waitFor(() => expect(writes(sent, 'POST', BALANCE)).toHaveLength(2));
  await vi.waitFor(() =>
    expect(find('[data-testid="split-balance"]').textContent?.trim()).toMatch(/^14\.50\b/),
  );
  expect(saveButton().disabled).toBe(true);
  const asked = writes(sent, 'POST', BALANCE).at(-1);
  if (asked === undefined) throw new Error('No balance asked for');
  expect(JSON.parse(await bodyOf(asked))).toEqual({ amount: '214.50', lines: ['180', '20'] });
  const fill = [...document.querySelectorAll('button')].find((button) =>
    button.textContent.includes('Uzupełnij ostatni'),
  );
  fill?.click();
  await flushPromises();
  expect(last.value).toBe('34,50');
  await vi.waitFor(() => expect(saveButton().disabled).toBe(false));
});

test('of two balances on their way, only the later one counts', async () => {
  let first: (response: Response) => void = () => undefined;
  const slow = new Promise<Response>((resolve) => (first = resolve));
  const even = Response.json({ remaining: '0.00', balanced: true, last_line: null });
  const sent = await open({ [BALANCE]: [slow, even] });
  await type('Kwota', '10');
  find('form [role="switch"]').click();
  await vi.waitFor(() => expect(writes(sent, 'POST', BALANCE)).toHaveLength(1));
  await type('Kwota', '12');
  await vi.waitFor(() => expect(writes(sent, 'POST', BALANCE)).toHaveLength(2));
  await flushPromises();
  first(Response.json({ remaining: '10.00', balanced: false, last_line: '10.00' }));
  await flushPromises();
  expect(find('[data-testid="split-balance"]').textContent).toContain('Zbilansowano');
  expect(saveButton().disabled).toBe(false);
});

test('a planned transfer settles its occurrence', async () => {
  const plan = {
    id: 8,
    name: 'Na oszczędności',
    amount: '500.00',
    type: 'transfer',
    account_id: 1,
    target_account_id: 3,
    category_id: null,
    description: null,
    payee_id: null,
    frequency: 'monthly',
    interval: 1,
    start_date: '2026-01-10',
    end_date: null,
    is_active: true,
    created_at: '',
    updated_at: '',
  };
  const sent = await open(
    {
      '/api/v1/planned-transactions/8': Response.json(plan),
      [TRANSFERS]: Response.json(
        { outgoing: row({ id: 41 }), incoming: row({ id: 42 }) },
        { status: 201 },
      ),
    },
    { plannedKey: 'planned:8:2026-12-10' },
  );
  await submit();
  expect(await sentBody(sent, 'POST', TRANSFERS)).toMatchObject({
    from_account_id: 1,
    to_account_id: 3,
    amount: '500.00',
    date: '2026-12-10',
    planned_transaction_id: 8,
  });
});

test('"Fill last" waits for the answer to the lines as they are now', async () => {
  const whole = { remaining: '214.50', balanced: false, last_line: null };
  const left = { remaining: '14.50', balanced: false, last_line: '34.50' };
  const sent = await open({ [BALANCE]: [Response.json(whole), Response.json(left)] });
  await type('Kwota', '214,50');
  find('form [role="switch"]').click();
  await vi.waitFor(() => expect(writes(sent, 'POST', BALANCE)).toHaveLength(1));
  const [first, last] = document.querySelectorAll<HTMLInputElement>('.split-amount input');
  if (first === undefined || last === undefined) throw new Error('No split lines');
  first.value = '180';
  first.dispatchEvent(new Event('input'));
  last.value = '20';
  last.dispatchEvent(new Event('input'));
  await vi.waitFor(() => expect(writes(sent, 'POST', BALANCE)).toHaveLength(2));
  await flushPromises();
  // A line changes again: the answer on screen is for the old lines until the next one.
  first.value = '170';
  first.dispatchEvent(new Event('input'));
  await flushPromises();
  const fill = [...document.querySelectorAll('button')].find((button) =>
    button.textContent.includes('Uzupełnij ostatni'),
  );
  expect(fill?.hasAttribute('disabled') || fill?.classList.contains('disabled')).toBe(true);
  fill?.click();
  await flushPromises();
  expect(last.value).toBe('20');
  expect(saveButton().disabled).toBe(true);
});
