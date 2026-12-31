// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { Dark, Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi, type Mock } from 'vitest';
import type { Component } from 'vue';
import { connectApi } from '../src/api/client';
import { reload } from '../src/browser';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import AppearancePanel from '../src/screens/settings/AppearancePanel.vue';
import FeaturesPanel from '../src/screens/settings/FeaturesPanel.vue';
import GeneralPanel from '../src/screens/settings/GeneralPanel.vue';
import { useSessionStore } from '../src/stores/session';
import { bodyOf, mockFetch, refusal, session, type SentRequest } from './support';

vi.mock('../src/browser', () => ({
  leave: vi.fn(),
  holdForSignOut: vi.fn(),
  reload: vi.fn(),
  currentPath: () => '/settings/general',
}));

const SESSION = '/api/v1/session';
const ACCOUNTS = '/api/v1/accounts/';
const SCAN = '/api/v1/payees/merges/scan';
const RESET = '/api/v1/session/getting-started/reset';

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/settings/general',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('en');
  (reload as Mock).mockClear();
  notify.mockClear();
});

async function open(panel: Component, answers: Parameters<typeof mockFetch>[0]) {
  const sent = mockFetch({ [ACCOUNTS]: Response.json([]), ...answers });
  const pinia = createPinia();
  setActivePinia(pinia);
  useSessionStore().replace(session({ language: 'en' }));
  const page = mount(panel, {
    attachTo: document.body,
    global: { plugins: [pinia, [Quasar, { plugins: { Dark, Notify } }]] },
  });
  vi.spyOn(Notify, 'create').mockImplementation((options) => {
    notify(options);
    return () => undefined;
  });
  await flushPromises();
  return { sent, page };
}

async function sentBody(request: SentRequest | undefined): Promise<unknown> {
  if (request === undefined) throw new Error('Nothing was sent');
  return JSON.parse(await bodyOf(request));
}

/** The toasts asked for; `Notify.create` exists once Quasar is installed. */
const notify = vi.fn<(options: string | { message?: unknown }) => void>();

/** What the toasts of the test said. */
function toasts(): string {
  return notify.mock.calls
    .map(([options]) => (typeof options === 'string' ? options : String(options.message)))
    .join('|');
}

function writes(sent: ReturnType<typeof mockFetch>, method: string, path: string) {
  return sent.filter((request) => request.method === method && request.path === path);
}

test('a toggle saves with the proof and shows what the server kept', async () => {
  const kept = session({ language: 'en', transactions_upcoming_days: 30 });
  const { sent, page } = await open(FeaturesPanel, {
    [SESSION]: [new Response(null, { status: 204 }), Response.json(kept)],
  });
  const thirty = [...document.querySelectorAll('button')].find(
    (button) => button.textContent?.trim() === '30 days',
  );
  thirty?.click();
  await flushPromises();

  const [patch] = writes(sent, 'PATCH', SESSION);
  expect(patch?.csrf).toBe('token-1');
  expect(await sentBody(patch)).toEqual({ transactions_upcoming_days: 30 });
  expect(useSessionStore().current().transactions_upcoming_days).toBe(30);
  expect(toasts()).toContain('Settings saved.');
  page.unmount();
});

test('a refused number is shown at its field until it is back at the kept one', async () => {
  const { sent, page } = await open(FeaturesPanel, {
    [SESSION]: refusal(422, 'validation_error', {
      message: 'Input should be less than or equal to 30',
      field: 'transfer_pairing_days',
    }),
  });
  const input = document.querySelector<HTMLInputElement>('input[aria-label="Max days apart"]');
  if (input === null) throw new Error('No pairing field');
  input.value = '31';
  input.dispatchEvent(new Event('input'));
  await vi.waitFor(() => expect(document.querySelector('[role="alert"]')).not.toBeNull(), {
    timeout: 2000,
  });
  expect(useSessionStore().current().transfer_pairing_days).toBe(3);

  // Back at the kept value: nothing to save, and nothing wrong any more.
  input.value = '3';
  input.dispatchEvent(new Event('input'));
  await vi.waitFor(() => expect(document.querySelector('[role="alert"]')).toBeNull(), {
    timeout: 2000,
  });
  expect(sent.filter((request) => request.method === 'PATCH')).toHaveLength(1);
  page.unmount();
});

test("the choices of the ledger are the API's", async () => {
  const { page } = await open(FeaturesPanel, {});
  const labels = [...document.querySelectorAll('[role="group"] button')].map((button) =>
    button.textContent?.trim(),
  );
  expect(labels).toEqual(
    expect.arrayContaining(['Off', '7 days', '30 days', '50', '500', 'None', 'Month']),
  );
  page.unmount();
});

test('the tolerance is sent with two places', async () => {
  const { sent, page } = await open(FeaturesPanel, {
    [SESSION]: [new Response(null, { status: 204 }), Response.json(session())],
  });
  const input = document.querySelector<HTMLInputElement>('input[aria-label="Amount tolerance"]');
  if (input === null) throw new Error('No tolerance field');
  input.value = '1.5';
  input.dispatchEvent(new Event('input'));
  await vi.waitFor(() => expect(writes(sent, 'PATCH', SESSION)).toHaveLength(1), {
    timeout: 2000,
  });
  const [patch] = writes(sent, 'PATCH', SESSION);
  expect(await sentBody(patch)).toEqual({ transfer_amount_tolerance: '1.50' });
  page.unmount();
});

test('the merge scan says what it merged and proposes', async () => {
  const { sent, page } = await open(FeaturesPanel, {
    [SCAN]: Response.json({ merged: 1, proposals: 2 }),
  });
  const run = [...document.querySelectorAll('button')].find((button) =>
    button.textContent?.includes('Run merge scan now'),
  );
  run?.click();
  await flushPromises();
  expect(writes(sent, 'POST', SCAN)).toHaveLength(1);
  expect(toasts()).toContain('Merge scan done: 1 merged, 2 proposal(s) to review.');
  page.unmount();
});

test('Getting started is reset with one write', async () => {
  const { sent, page } = await open(FeaturesPanel, {
    [RESET]: new Response(null, { status: 204 }),
  });
  const reset = [...document.querySelectorAll('button')].find((button) =>
    button.textContent?.includes('Reset Getting Started'),
  );
  reset?.click();
  await flushPromises();
  expect(writes(sent, 'POST', RESET)).toHaveLength(1);
  expect(toasts()).toContain('Getting Started restored.');
  page.unmount();
});

test('a new language loads the page again in it', async () => {
  const { sent, page } = await open(GeneralPanel, {
    [SESSION]: new Response(null, { status: 204 }),
  });
  const select = page.findComponent({ name: 'QSelect' });
  select.vm.$emit('update:model-value', 'pl');
  await flushPromises();
  const [patch] = writes(sent, 'PATCH', SESSION);
  expect(await sentBody(patch)).toEqual({ language: 'pl' });
  expect(reload).toHaveBeenCalledOnce();
  page.unmount();
});

test('the light theme is set once the server kept it', async () => {
  Dark.set(true);
  const { page } = await open(AppearancePanel, {
    [SESSION]: [
      new Response(null, { status: 204 }),
      Response.json(session({ language: 'en', dark_mode: false })),
    ],
  });
  const dark = [...document.querySelectorAll('button')].find(
    (button) => button.textContent?.trim() === 'Light',
  );
  dark?.click();
  await flushPromises();
  expect(Dark.isActive).toBe(false);
  page.unmount();
});
