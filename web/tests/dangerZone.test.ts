// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { connectApi } from '../src/api/client';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import DangerZoneCard from '../src/screens/settings/household/DangerZoneCard.vue';
import { useSessionStore } from '../src/stores/session';
import { bodyOf, mockFetch, refusal, session, type SentRequest } from './support';

const { leave, holdForSignOut } = vi.hoisted(() => ({
  leave: vi.fn<(url: string) => void>(),
  holdForSignOut: vi.fn<(on: boolean) => void>(),
}));
vi.mock('../src/browser', async (original) => ({
  ...(await original<typeof import('../src/browser')>()),
  leave,
  holdForSignOut,
}));

const DELETION = '/api/v1/account/deletion';
const DELETE = '/api/v1/account/delete';

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/settings/household',
  leave: vi.fn(),
  reload: vi.fn(),
});

const owner = Response.json({
  allowed: true,
  members: [
    { email: 'jan@example.com', role: 'owner' },
    { email: 'ania@example.com', role: 'member' },
  ],
});

beforeEach(async () => {
  await loadLanguage('en');
  leave.mockClear();
  holdForSignOut.mockClear();
});

const mounted: { unmount: () => void }[] = [];

afterEach(() => {
  // Unmounted, so that an open form of an earlier test claims no refusal.
  for (const card of mounted.splice(0)) card.unmount();
  document.body.innerHTML = '';
});

async function open(answers: Parameters<typeof mockFetch>[0]) {
  const sent = mockFetch(answers);
  const pinia = createPinia();
  setActivePinia(pinia);
  useSessionStore().replace(session({ language: 'en' }));
  const card = mount(DangerZoneCard, {
    attachTo: document.body,
    global: { plugins: [pinia, [Quasar, { plugins: { Notify } }]] },
  });
  mounted.push(card);
  vi.spyOn(Notify, 'create').mockImplementation(() => () => undefined);
  await flushPromises();
  return { sent, card };
}

function button(label: string): HTMLButtonElement {
  const found = [...document.querySelectorAll<HTMLButtonElement>('button')].find((each) =>
    each.textContent?.includes(label),
  );
  if (found === undefined) throw new Error(`No button "${label}"`);
  return found;
}

function passphraseField(): HTMLInputElement | null {
  return document.querySelector<HTMLInputElement>('[aria-label="Data passphrase"]');
}

async function fill(value: string): Promise<void> {
  const input = passphraseField();
  if (input === null) throw new Error('No passphrase field');
  input.value = value;
  input.dispatchEvent(new Event('input'));
  await flushPromises();
}

function submit(): void {
  document.querySelector('form')?.dispatchEvent(new Event('submit', { cancelable: true }));
}

function deletes(sent: SentRequest[]): SentRequest[] {
  return sent.filter((request) => request.method === 'POST' && request.path === DELETE);
}

async function toPassphrase(): Promise<void> {
  button('Delete my account').click();
  await flushPromises();
  submit();
  await flushPromises();
}

test('a member who is not the owner sees no Danger zone', async () => {
  await open({ [DELETION]: Response.json({ allowed: false, members: [] }) });
  expect(document.querySelector('[data-testid="danger-zone"]')).toBeNull();
});

test('the owner sees who loses access before the passphrase is asked', async () => {
  await open({ [DELETION]: owner });
  button('Delete my account').click();
  await flushPromises();

  const members = document.querySelector('[data-testid="delete-account-members"]');
  expect(members?.textContent).toContain('jan@example.com · owner');
  expect(members?.textContent).toContain('ania@example.com · member');
  expect(passphraseField()).toBeNull();

  submit();
  await flushPromises();
  expect(passphraseField()).not.toBeNull();
});

test('the passphrase is sent once, however often the form is submitted', async () => {
  let answer: (response: Response) => void = () => undefined;
  const pending = new Promise<Response>((resolve) => (answer = resolve));
  const { sent } = await open({ [DELETION]: owner, [DELETE]: pending });
  await toPassphrase();
  await fill('the passphrase of jan@example.com');

  submit();
  submit();
  submit();
  answer(new Response(null, { status: 204 }));
  await flushPromises();

  const [only, ...more] = deletes(sent);
  expect(only).toBeDefined();
  expect(more).toHaveLength(0);
  if (only === undefined) return;
  expect(JSON.parse(await bodyOf(only))).toEqual({
    passphrase: 'the passphrase of jan@example.com',
  });
  expect(holdForSignOut).toHaveBeenCalledWith(true);
  expect(leave).toHaveBeenCalledWith('/login');
});

test('a wrong passphrase stands at its field and the page stays', async () => {
  await open({
    [DELETION]: owner,
    [DELETE]: refusal(422, 'wrong_passphrase', { field: 'passphrase' }),
  });
  await toPassphrase();
  await fill('not the passphrase');

  submit();
  await flushPromises();

  expect(leave).not.toHaveBeenCalled();
  expect(holdForSignOut).toHaveBeenLastCalledWith(false);
  expect(document.body.textContent).toContain('refused: wrong_passphrase');
  // Not kept in the field for another try.
  expect(passphraseField()?.value).toBe('');
});

test('closing the dialog forgets the passphrase and starts again at the members', async () => {
  await open({ [DELETION]: owner });
  await toPassphrase();
  await fill('half typed');

  button('Cancel').click();
  await flushPromises();
  await vi.waitFor(() => expect(document.querySelector('form')).toBeNull());
  button('Delete my account').click();
  await flushPromises();

  expect(passphraseField()).toBeNull();
  submit();
  await flushPromises();
  expect(passphraseField()?.value).toBe('');
});
