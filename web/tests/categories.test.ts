// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { connectApi } from '../src/api/client';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import CategoriesScreen from '../src/screens/categories/CategoriesScreen.vue';
import type { Category } from '../src/screens/categories/tree';
import { mockFetch, refusal, session } from './support';

const CATEGORIES = '/api/v1/categories/';
const TREE = `${CATEGORIES}tree`;

function category(id: number, name: string, changes: Partial<Category> = {}): Category {
  const day = '2026-01-01T00:00:00';
  return {
    ...{ id, name, type: 'expense', parent_id: null, created_at: day, updated_at: day },
    ...{ is_subscriptions_root: false, children: [], ...changes },
  };
}

const bread = category(3, 'Pieczywo', { parent_id: 2 });
const groceries = category(2, 'Zakupy', { parent_id: 1, children: [bread] });
const food = category(1, 'Jedzenie', { children: [groceries] });
const salary = category(4, 'Pensja', { type: 'income' });
const subscriptions = category(5, 'Subskrypcje', { is_subscriptions_root: true });

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/categories',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('pl');
});

async function open(answers: Parameters<typeof mockFetch>[0]) {
  const sent = mockFetch(answers);
  const screen = mount(CategoriesScreen, {
    attachTo: document.body,
    global: { plugins: [createPinia(), [Quasar, { plugins: { Notify } }]] },
  });
  await flushPromises();
  return { sent, screen };
}

function button(name: string, within: ParentNode = document): HTMLElement {
  const all = [...within.querySelectorAll<HTMLElement>('button')];
  const found = all.find((b) => (b.getAttribute('aria-label') ?? b.textContent).endsWith(name));
  if (found === undefined) throw new Error(`No button "${name}"`);
  return found;
}

function row(name: string): Element {
  const all = [...document.querySelectorAll('.k-cat-row')];
  const found = all.find((r) => r.querySelector('.category-name')?.textContent === name);
  if (found === undefined) throw new Error(`No row "${name}"`);
  return found;
}

async function click(target: HTMLElement): Promise<void> {
  target.click();
  await flushPromises();
}

async function submit(times = 1): Promise<void> {
  const form = document.querySelector('form');
  for (let i = 0; i < times; i += 1) form?.dispatchEvent(new Event('submit', { cancelable: true }));
  await flushPromises();
}

/** What a select of the form shows. */
function shown(label: string): string | undefined {
  const field = document.querySelector(`.q-dialog [aria-label="${label}"]`)?.closest('.q-field');
  return field?.querySelector('.q-field__native')?.textContent;
}

async function choose(label: string, option: string): Promise<void> {
  const field = document.querySelector<HTMLElement>(`.q-dialog [aria-label="${label}"]`);
  field?.closest('.q-field')?.querySelector<HTMLElement>('.q-field__control')?.click();
  await vi.waitFor(() => expect(document.querySelector('[role="option"]')).not.toBeNull());
  const options = [...document.querySelectorAll<HTMLElement>('[role="option"]')];
  await click(options.find((o) => o.textContent === option) as HTMLElement);
  await vi.waitFor(() => expect(document.querySelector('[role="option"]')).toBeNull());
}

test('each tree counts its categories, and a third level from old data is shown too', async () => {
  const { screen } = await open({ [TREE]: Response.json([food, salary, subscriptions]) });
  expect(screen.findAll('.q-badge').map((badge) => badge.text())).toEqual(['1', '4']);
  expect(screen.findAll('.k-subcat-label').map((name) => name.text())).toEqual([
    'Zakupy',
    'Pieczywo',
  ]);
  expect(row('Subskrypcje').querySelector('[aria-label="Usuń"]')).toBeNull();
  expect(row('Jedzenie').querySelector('[aria-label="Usuń"]')).not.toBeNull();
  screen.unmount();
});

test('a tree that cannot be read offers to try again', async () => {
  const { screen } = await open({ [TREE]: [refusal(500, 'internal_error'), Response.json([])] });
  expect(screen.text()).not.toContain('Brak kategorii.');
  await click(button('Spróbuj ponownie'));
  expect(screen.text().match(/Brak kategorii\./g)).toHaveLength(2);
  screen.unmount();
});

test('the other type has no parent chosen, and the first one has its own again', async () => {
  const { screen } = await open({ [TREE]: Response.json([food, salary]) });
  await click(button('Dodaj podkategorię', row('Jedzenie')));
  expect(shown('Kategoria nadrzędna')).toBe('Jedzenie');
  await choose('Typ', 'Przychód');
  expect(shown('Kategoria nadrzędna')).toBe('— Brak (poziom główny) —');
  await choose('Typ', 'Wydatek');
  expect(shown('Kategoria nadrzędna')).toBe('Jedzenie');
  screen.unmount();
});

test('a parent that is a subcategory itself stays chosen when its child is edited', async () => {
  const { screen } = await open({ [TREE]: Response.json([food]) });
  await click(button('Edytuj', row('Pieczywo')));
  expect(shown('Kategoria nadrzędna')).toBe('Zakupy');
  screen.unmount();
});

test('the root of the subscriptions keeps its type and its place', async () => {
  const { screen } = await open({ [TREE]: Response.json([food, salary, subscriptions]) });
  await click(button('Edytuj', row('Subskrypcje')));
  expect(shown('Typ')).toBe('Wydatek');
  expect(document.querySelectorAll('.q-dialog .q-select.q-field--disabled')).toHaveLength(2);
  screen.unmount();
});

test('old data under a category can be put right, and that category is not deleted', async () => {
  const income = { ...subscriptions, type: 'income' as const, parent_id: 1 };
  const { screen } = await open({
    [TREE]: Response.json([{ ...food, children: [income] }, salary]),
  });
  expect(row('Jedzenie').querySelector('[aria-label="Usuń"]')).toBeNull();
  await click(button('Edytuj', row('Subskrypcje')));
  expect(shown('Kategoria nadrzędna')).toBe('Jedzenie');
  await choose('Typ', 'Wydatek');
  expect(shown('Kategoria nadrzędna')).toBe('— Brak (poziom główny) —');
  screen.unmount();
});

test('a held Enter saves once', async () => {
  const { sent, screen } = await open({
    [TREE]: Response.json([]),
    [CATEGORIES]: Response.json(food, { status: 201 }),
  });
  await click(button('Dodaj kategorię'));
  await submit(3);
  expect(sent.filter((request) => request.method === 'POST')).toHaveLength(1);
  screen.unmount();
});

test('a parent that is gone is said at its field; a category that is gone closes the form', async () => {
  const parent = { message_key: 'errors.category.parent_not_found', field: 'parent_id' };
  const { sent, screen } = await open({
    [TREE]: Response.json([food]),
    [`${CATEGORIES}2`]: [
      refusal(404, 'not_found', parent),
      refusal(404, 'not_found', { message_key: 'errors.category.not_found' }),
    ],
  });
  await click(button('Edytuj', row('Zakupy')));
  await submit();
  expect(document.querySelector('.q-field--error [role="alert"]')?.textContent).toBe(
    'Wybranej kategorii nadrzędnej już nie ma.',
  );
  expect(sent.filter((request) => request.path === TREE)).toHaveLength(1);
  await submit();
  await vi.waitFor(() => expect(document.querySelector('form')).toBeNull());
  expect(sent.filter((request) => request.path === TREE)).toHaveLength(2);
  screen.unmount();
});

test('a preview with nothing to add cannot be applied', async () => {
  const templates = '/api/v1/category-templates/';
  const single = { key: 'single', name: 'Singiel', description: 'Podstawy', repeatable: false };
  const rows = [{ label: 'Mieszkanie', type: 'expense', exists: true }];
  const { sent, screen } = await open({
    [TREE]: Response.json([]),
    [templates]: Response.json([single]),
    [`${templates}preview`]: Response.json({ keys: ['single'], rows, to_add: 0 }),
  });
  await click(button('Wczytaj szablon'));
  await submit();
  await vi.waitFor(() => {
    expect([...document.querySelectorAll('h2')].map((h) => h.textContent)).not.toContain(
      'Zbuduj drzewo z szablonów',
    );
    expect(document.querySelector('form')).not.toBeNull();
  });
  expect(document.querySelector('form')?.textContent).toContain('szablonów już istnieje.');
  expect(document.querySelector('[aria-label="Już istnieje"]')).not.toBeNull();
  await submit();
  expect(sent.map((request) => request.path)).not.toContain(`${templates}apply`);
  screen.unmount();
});
