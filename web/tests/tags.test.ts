// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { connectApi } from '../src/api/client';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import TagsScreen from '../src/screens/tags/TagsScreen.vue';
import { mockFetch, refusal, session } from './support';

const TAGS = '/api/v1/tags/';
const vacation = { id: 5, name: 'Wakacje', color: '#2E7D32', icon: 'flight', description: null };
const plain = { id: 6, name: 'Inne', color: null, icon: null, description: null };

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/tags',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('pl');
});

async function open(answers: Parameters<typeof mockFetch>[0]) {
  const sent = mockFetch(answers);
  const screen = mount(TagsScreen, {
    attachTo: document.body,
    global: { plugins: [createPinia(), [Quasar, { plugins: { Notify } }]] },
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

function fieldValue(label: string): string | undefined {
  return document.querySelector<HTMLInputElement>(`[aria-label="${label}"]`)?.value;
}

test('a tag without a colour or an icon is shown grey, with the plain label', async () => {
  const { screen } = await open({ [TAGS]: Response.json([vacation, plain]) });
  const [first, second] = screen.findAll('.q-card').map((card) => card.text());
  expect(first).toContain('#2E7D32');
  expect(second).toContain('#9E9E9E');
  screen.unmount();
});

test('an empty list says how to begin, and only once it is known to be empty', async () => {
  const { screen } = await open({ [TAGS]: Response.json([]) });
  expect(screen.text()).toContain('Brak tagów.');
  screen.unmount();
});

test('a list that cannot be read offers to try again', async () => {
  const { screen } = await open({
    [TAGS]: [refusal(500, 'internal_error'), Response.json([vacation])],
  });
  expect(screen.text()).not.toContain('Brak tagów.');
  await click('Spróbuj ponownie');
  expect(screen.text()).toContain('Wakacje');
  screen.unmount();
});

test('a refusal that names a field is shown there, translated, and the dialog stays', async () => {
  const taken = {
    message_key: 'errors.tag.name_taken',
    params: { name: 'Wakacje' },
    field: 'name',
  };
  const { screen } = await open({
    [TAGS]: [Response.json([vacation]), refusal(409, 'conflict', taken)],
  });
  await click('Dodaj tag');
  await submit();
  expect(document.querySelector('.q-field--error [role="alert"]')?.textContent).toBe(
    'Tag "Wakacje" już istnieje.',
  );
  expect(document.querySelectorAll('.q-field--error')).toHaveLength(1);
  expect(document.querySelector('.q-notification')).toBeNull();
  screen.unmount();
});

test('a held Enter saves once', async () => {
  const { sent, screen } = await open({ [TAGS]: Response.json([]) });
  await click('Dodaj tag');
  const form = document.querySelector('form');
  for (let i = 0; i < 3; i += 1) form?.dispatchEvent(new Event('submit', { cancelable: true }));
  await flushPromises();
  expect(sent.filter((request) => request.method === 'POST')).toHaveLength(1);
  screen.unmount();
});

test('the form starts from its tag each time, not from the last edit', async () => {
  const { screen } = await open({ [TAGS]: Response.json([vacation]) });
  await click('Edytuj');
  expect(fieldValue('Nazwa tagu')).toBe('Wakacje');
  expect(fieldValue('Kolor')).toBe('#2E7D32');
  await click('Anuluj');
  await vi.waitFor(() => expect(document.querySelector('form')).toBeNull());
  await click('Dodaj tag');
  expect(fieldValue('Nazwa tagu')).toBe('');
  expect(fieldValue('Kolor')).toBe('#42A5F5');
  screen.unmount();
});

test('saving a tag that was deleted meanwhile closes the form and reads the list again', async () => {
  const { screen } = await open({
    [TAGS]: [Response.json([vacation]), Response.json([plain])],
    [`${TAGS}5`]: refusal(404, 'not_found', { message_key: 'errors.tag.not_found' }),
  });
  await click('Edytuj');
  await submit();
  await vi.waitFor(() => expect(document.querySelector('form')).toBeNull());
  expect(screen.text()).toContain('Inne');
  expect(screen.text()).not.toContain('Wakacje');
  screen.unmount();
});
