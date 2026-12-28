// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { createMemoryHistory, createRouter } from 'vue-router';
import { connectApi } from '../src/api/client';
import type { components } from '../src/generated/api';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import GiftsScreen from '../src/screens/gifts/GiftsScreen.vue';
import { writeQueue } from '../src/screens/gifts/queue';
import { useSessionStore } from '../src/stores/session';
import { bodyOf, mockFetch, refusal, session } from './support';

type Grid = components['schemas']['GiftGrid'];

const GRID = '/api/v1/gifts/grid';
const CELL = '/api/v1/gifts/years/2026/cells/1/2';

function grid(changes: Partial<Grid> = {}): Grid {
  return {
    year: 2026,
    people: [{ id: 1, name: 'Mama', position: 0, archived: false }],
    occasions: [{ id: 2, name: 'Urodziny', position: 0, archived: false }],
    cells: [{ id: 9, person_id: 1, occasion_id: 2, amount: '200.00', note: null, bought: false }],
    row_totals: { 1: '200.00' },
    column_totals: { 2: '200.00' },
    total: '200.00',
    previous_year_has_cells: false,
    copy_from_year: null,
    previous_year: 2025,
    next_year: 2027,
    started: true,
    ...changes,
  };
}

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/wizard/gifts',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('en');
});

async function open(answers: Parameters<typeof mockFetch>[0]) {
  const sent = mockFetch({ [GRID]: Response.json(grid()), ...answers });
  const pinia = createPinia();
  setActivePinia(pinia);
  useSessionStore().replace(session({ language: 'en' }));
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/wizard/gifts', component: GiftsScreen }],
  });
  await router.push('/wizard/gifts');
  const screen = mount(GiftsScreen, {
    attachTo: document.body,
    global: { plugins: [pinia, router, [Quasar, { plugins: { Notify } }]] },
  });
  await flushPromises();
  return { sent, screen };
}

function cell(): HTMLInputElement {
  const found = document.querySelector<HTMLInputElement>('input[aria-label="Mama, Urodziny"]');
  if (found === null) throw new Error('No cell');
  return found;
}

function total(): string {
  return document.querySelector('[data-testid="gift-total"]')?.textContent?.trim() ?? '';
}

test('the queue shows only the answer of the last write', async () => {
  const shown: number[] = [];
  const reread = vi.fn(() => Promise.resolve());
  const enqueue = writeQueue((answer) => shown.push(answer.year), reread);
  let first: (value: Grid) => void = () => undefined;
  const started: number[] = [];

  const one = enqueue(() => {
    started.push(1);
    return new Promise<Grid>((resolve) => (first = resolve));
  });
  const two = enqueue(() => {
    started.push(2);
    return Promise.resolve(grid({ year: 2042 }));
  });
  await flushPromises();
  // The second waits for the first: its answer holds both writes.
  expect(started).toEqual([1]);
  first(grid({ year: 2041 }));
  await Promise.all([one, two]);
  expect(started).toEqual([1, 2]);
  expect(shown).toEqual([2042]);
  expect(reread).not.toHaveBeenCalled();

  await enqueue(() => Promise.resolve(undefined));
  expect(reread).toHaveBeenCalledOnce();
});

test('a grid that fails to load offers to try again', async () => {
  const { screen } = await open({ [GRID]: refusal(500, 'internal_error') });
  expect(document.body.textContent).toContain('Try again');
  screen.unmount();
});

test('a family that never had an occasion gets the defaults once', async () => {
  const { sent, screen } = await open({
    [GRID]: [
      Response.json(grid({ started: false, occasions: [], cells: [] })),
      Response.json(grid()),
    ],
    '/api/v1/gifts/occasions/defaults': Response.json({ created: true }),
  });
  const posts = sent.filter((request) => request.method === 'POST');
  expect(posts.map((request) => request.path)).toEqual(['/api/v1/gifts/occasions/defaults']);
  expect(document.body.textContent).toContain('Urodziny');
  screen.unmount();
});

test('Enter and leaving the cell save once, and the totals are the answer', async () => {
  const { sent, screen } = await open({
    [CELL]: Response.json(grid({ total: '250.50', row_totals: { 1: '250.50' } })),
  });
  const input = cell();
  input.dispatchEvent(new Event('focus'));
  input.value = '250,5';
  input.dispatchEvent(new Event('input'));
  input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', keyCode: 13 }));
  input.dispatchEvent(new Event('blur'));
  await flushPromises();

  const puts = sent.filter((request) => request.method === 'PUT');
  expect(puts).toHaveLength(1);
  const bodies = await Promise.all(puts.map(bodyOf));
  expect(bodies.map((body) => JSON.parse(body) as unknown)).toEqual([{ amount: '250.5' }]);
  expect(total()).toBe('250.50');
  screen.unmount();
});

test('an amount left as it was is not saved', async () => {
  const { sent, screen } = await open({});
  const input = cell();
  input.dispatchEvent(new Event('focus'));
  input.value = '200';
  input.dispatchEvent(new Event('input'));
  input.dispatchEvent(new Event('blur'));
  await flushPromises();
  expect(sent.filter((request) => request.method !== 'GET')).toEqual([]);
  screen.unmount();
});
