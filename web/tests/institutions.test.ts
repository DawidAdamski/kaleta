// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { connectApi } from '../src/api/client';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import InstitutionsScreen from '../src/screens/institutions/InstitutionsScreen.vue';
import { mockFetch, refusal, session } from './support';

const LIST = '/api/v1/institutions/';
const ONE = `${LIST}5`;
const LOGO = `${ONE}/logo`;
const bank = {
  id: 5,
  name: 'Bank Klonowy',
  type: 'bank',
  color: null,
  website: 'javascript:alert(1)',
  description: null,
  has_logo: false,
  created_at: '2026-12-01T10:00:00Z',
  updated_at: '2026-12-01T10:00:00.123456Z',
};
const withLogo = { ...bank, has_logo: true };

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/institutions',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('pl');
});

async function open(answers: Parameters<typeof mockFetch>[0]) {
  const sent = mockFetch(answers);
  const screen = mount(InstitutionsScreen, {
    attachTo: document.body,
    global: { plugins: [createPinia(), [Quasar, { plugins: { Notify } }]] },
  });
  await flushPromises();
  const writes = () =>
    sent.filter(({ method }) => method !== 'GET').map(({ method, path }) => `${method} ${path}`);
  return { sent, screen, writes };
}

async function click(name: string): Promise<void> {
  const all = [...document.querySelectorAll<HTMLElement>('button')];
  const found = all.findLast((b) => (b.getAttribute('aria-label') ?? b.textContent).endsWith(name));
  if (found === undefined) throw new Error(`No button "${name}"`);
  found.click();
  await flushPromises();
}

async function submit(): Promise<void> {
  document.querySelector('form')?.dispatchEvent(new Event('submit', { cancelable: true }));
  await flushPromises();
}

async function chooseLogo(name = 'logo.png'): Promise<void> {
  const input = document.querySelector<HTMLInputElement>('input[type="file"]');
  if (input === null) throw new Error('No file input');
  const file = new File(['picture'], name, { type: 'image/png' });
  Object.defineProperty(input, 'files', { value: [file], configurable: true });
  input.dispatchEvent(new Event('change'));
  await flushPromises();
}

const formGone = () => vi.waitFor(() => expect(document.querySelector('form')).toBeNull());

test('an empty list says how to begin', async () => {
  const { screen } = await open({ [LIST]: Response.json([]) });
  expect(screen.text()).toContain('Brak instytucji.');
  screen.unmount();
});

test('a website is text, whatever it says, and never a link', async () => {
  const { screen } = await open({ [LIST]: Response.json([bank]) });
  expect(screen.text()).toContain('javascript:alert(1)');
  expect(screen.find('a').exists()).toBe(false);
  screen.unmount();
});

test('a logo has the time of the last change in its address; the letter is under it', async () => {
  const { screen } = await open({ [LIST]: Response.json([withLogo]) });
  const logo = screen.get('img');
  expect(logo.attributes('src')).toBe(`${LOGO}?v=2026-12-01T10%3A00%3A00.123456Z`);
  await logo.trigger('error');
  expect(screen.find('img').exists()).toBe(false);
  expect(screen.get('.spa-avatar').text()).toBe('B');
  screen.unmount();
});

test.each([
  ['the network failed', new Error('offline')],
  ['the server failed', refusal(500, 'internal_error')],
])('when %s for the logo, saving again adds no second institution', async (_why, failure) => {
  const { sent, screen, writes } = await open({
    [LIST]: [Response.json([]), Response.json(bank, { status: 201 }), Response.json([bank])],
    [ONE]: Response.json(bank),
    [LOGO]: [failure, Response.json(withLogo)],
  });
  // Quasar sets `create` when the screen is mounted, so not before.
  const toasts = vi.spyOn(Notify, 'create');
  await click('Dodaj instytucję');
  await chooseLogo();
  await submit();
  expect(document.querySelector('form')).not.toBeNull();
  expect(document.querySelector('.q-dialog h2')?.textContent).toBe('Edytuj instytucję');
  expect(toasts.mock.calls.map(([toast]) => (toast as { type: string }).type)).toEqual([
    'negative',
    'positive',
  ]);
  expect(document.querySelector('.spa-file')?.textContent).toContain('logo.png');

  await submit();
  await formGone();
  expect(writes()).toEqual([`POST ${LIST}`, `PUT ${LOGO}`, `PUT ${ONE}`, `PUT ${LOGO}`]);
  expect(sent.every(({ method, csrf }) => method === 'GET' || csrf === 'token-1')).toBe(true);
  screen.unmount();
});

test('a held Enter saves the institution and its logo once', async () => {
  const { screen, writes } = await open({
    [LIST]: [Response.json([]), Response.json(bank, { status: 201 }), Response.json([withLogo])],
    [LOGO]: Response.json(withLogo),
  });
  await click('Dodaj instytucję');
  await chooseLogo();
  const form = document.querySelector('form');
  for (let i = 0; i < 3; i += 1) form?.dispatchEvent(new Event('submit', { cancelable: true }));
  await flushPromises();
  await formGone();
  expect(writes()).toEqual([`POST ${LIST}`, `PUT ${LOGO}`]);
  screen.unmount();
});

test('a file of another kind is refused at the field, and not sent', async () => {
  const { screen, writes } = await open({
    [LIST]: Response.json([bank]),
    [ONE]: Response.json(bank),
  });
  await click('Edytuj');
  await chooseLogo('notatki.txt');
  expect(document.querySelector('.spa-file [role="alert"]')?.textContent).toBe(
    'Tego rodzaju pliku nie można tu użyć. Wybierz jeden z: SVG, PNG, JPG, WEBP.',
  );
  await submit();
  await formGone();
  expect(writes()).toEqual([`PUT ${ONE}`]);
  screen.unmount();
});

test.each([
  ['institution', { [ONE]: refusal(404, 'not_found') }],
  ['logo', { [ONE]: Response.json(withLogo), [LOGO]: refusal(404, 'not_found') }],
])('a 404 for the %s closes the form and reads the list again', async (_what, answers) => {
  const { screen } = await open({
    [LIST]: [Response.json([withLogo]), Response.json([])],
    ...answers,
  });
  await click('Edytuj');
  await click('Usuń logo');
  await submit();
  await formGone();
  expect(screen.text()).toContain('Brak instytucji.');
  screen.unmount();
});
