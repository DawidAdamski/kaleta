// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { connectApi } from '../src/api/client';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import RulesScreen from '../src/screens/rules/RulesScreen.vue';
import { useSessionStore } from '../src/stores/session';
import { mockFetch, refusal, session } from './support';

const RULES = '/api/v1/categorisation-rules/';
const RULE = `${RULES}3`;
const CATEGORIES = '/api/v1/categories/options';

const lidl = {
  id: 3,
  pattern: 'LIDL',
  match_mode: 'contains',
  category_id: 5,
  category_name: 'Żywność',
  is_active: true,
  priority: 10,
};
const food = { id: 5, label: 'Zakupy → Żywność', type: 'expense' };
const gone = { message_key: 'errors.rule.rule_not_found', params: { rule_id: '3' } };

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/rules',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('pl');
});

async function open(answers: Parameters<typeof mockFetch>[0]) {
  const sent = mockFetch({
    [RULES]: Response.json([lidl]),
    [CATEGORIES]: Response.json([food]),
    ...answers,
  });
  const pinia = createPinia();
  setActivePinia(pinia);
  useSessionStore().replace(session());
  const screen = mount(RulesScreen, {
    attachTo: document.body,
    global: { plugins: [pinia, [Quasar, { plugins: { Notify } }]] },
  });
  await flushPromises();
  return { sent, screen };
}

function find(selector: string): HTMLElement {
  const found = document.querySelector<HTMLElement>(selector);
  if (found === null) throw new Error(`Nothing matches ${selector}`);
  return found;
}

async function click(selector: string): Promise<void> {
  find(selector).click();
  await flushPromises();
}

async function submit(): Promise<void> {
  find('form').dispatchEvent(new Event('submit', { cancelable: true }));
  await flushPromises();
}

function reads(sent: Awaited<ReturnType<typeof open>>['sent'], path: string): number {
  return sent.filter((request) => request.method === 'GET' && request.path === path).length;
}

test('a rule that is gone closes the form, and the list is read again', async () => {
  const { sent, screen } = await open({
    [RULES]: [Response.json([lidl]), Response.json([])],
    [RULE]: refusal(404, 'not_found', gone),
  });
  await click('button[aria-label="Edytuj"]');
  await submit();
  await vi.waitFor(() => expect(document.querySelector('form')).toBeNull());
  expect(reads(sent, RULES)).toBe(2);
  expect(screen.text()).toContain('Brak reguł.');
  screen.unmount();
});

test('a category that is gone is refused at its field, and the picker is read again', async () => {
  const { sent, screen } = await open({
    [RULE]: refusal(404, 'not_found', {
      message_key: 'errors.rule.category_not_found',
      params: { category_id: '5' },
      field: 'category_id',
    }),
  });
  await click('button[aria-label="Edytuj"]');
  await submit();
  expect(find('form [role="alert"]').textContent).toBe('Tej kategorii już nie ma. Wybierz inną.');
  expect(reads(sent, CATEGORIES)).toBe(2);
  screen.unmount();
});

test('two quick saves are one rule', async () => {
  let answer: (response: Response) => void = () => undefined;
  const slow = new Promise<Response>((resolve) => (answer = resolve));
  const { sent, screen } = await open({ [RULE]: slow });
  await click('button[aria-label="Edytuj"]');
  await submit();
  await submit();
  answer(Response.json(lidl));
  await flushPromises();
  expect(sent.filter((request) => request.method === 'PUT')).toHaveLength(1);
  screen.unmount();
});

test('deleting a rule that is gone reads the list again', async () => {
  const { sent, screen } = await open({
    [RULES]: [Response.json([lidl]), Response.json([])],
    [RULE]: refusal(404, 'not_found', gone),
  });
  await click('button[aria-label="Usuń"]');
  expect(find('.q-dialog').textContent).toContain('Usunąć regułę "LIDL" → Żywność?');
  await click('.q-dialog .bg-negative');
  expect(reads(sent, RULES)).toBe(2);
  expect(screen.text()).toContain('Brak reguł.');
  screen.unmount();
});

test('categories that did not load are asked for again with the form', async () => {
  const { sent, screen } = await open({
    [CATEGORIES]: [refusal(500, 'internal_error'), Response.json([food])],
  });
  expect(screen.text()).toContain('LIDL');
  await click('button[aria-label="Edytuj"]');
  expect(reads(sent, CATEGORIES)).toBe(2);
  const input = find('form input[aria-label="Kategoria"]') as HTMLInputElement;
  await vi.waitFor(() => expect(input.value).toBe('Zakupy → Żywność'));
  screen.unmount();
});

test('a list that does not load can be asked for again', async () => {
  const { screen } = await open({
    [RULES]: [refusal(500, 'internal_error'), Response.json([lidl])],
  });
  expect(screen.text()).not.toContain('Brak reguł.');
  await click('.spa-load-failed button');
  expect(screen.text()).toContain('LIDL');
  screen.unmount();
});
