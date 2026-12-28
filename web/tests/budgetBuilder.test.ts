// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { createMemoryHistory } from 'vue-router';
import { connectApi } from '../src/api/client';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import { createAppRouter } from '../src/router';
import BudgetBuilderScreen from '../src/screens/wizard/budget-builder/BudgetBuilderScreen.vue';
import { edited, request } from '../src/screens/wizard/budget-builder/plan';
import { mockFetch, refusal, session } from './support';

const BUILDER = '/api/v1/yearly-plans/builder';
const OPTIONS = '/api/v1/categories/options';
const section = { pulled: null, total: '0.00' };
const empty = {
  plan: { year: 2026, income_lines: [], fixed_lines: [], variable_lines: [], reserves_lines: [] },
  pulled: { income: [], fixed: [], variable: [], reserves: [] },
  totals: { income: section, fixed: section, variable: section, reserves: section },
  default_category_id: null,
};

connectApi({
  current: () => session({ language: 'en' }),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/wizard/budget-builder',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('en');
});

async function open(answers: Parameters<typeof mockFetch>[0]) {
  const sent = mockFetch(answers);
  const router = createAppRouter({}, createMemoryHistory());
  mount(BudgetBuilderScreen, {
    attachTo: document.body,
    global: { plugins: [createPinia(), router, [Quasar, { plugins: { Notify } }]] },
  });
  await flushPromises();
  return sent;
}

test('a plan that did not load can be read again', async () => {
  await open({
    [BUILDER]: [refusal(500, 'internal_error'), Response.json(empty)],
    [OPTIONS]: Response.json([]),
  });
  expect(document.body.textContent).toContain('Try again');

  const retry = [...document.querySelectorAll('button')].find((b) =>
    b.textContent.includes('Try again'),
  );
  retry?.click();
  await flushPromises();
  expect(document.body.textContent).toContain('No variable expenses yet.');
});

test('a variable line needs an expense category first', async () => {
  await open({ [BUILDER]: Response.json(empty), [OPTIONS]: Response.json([]) });
  const notify = vi.spyOn(Notify, 'create');

  const adds = [...document.querySelectorAll('button')].filter((b) =>
    b.textContent.includes('Add line'),
  );
  // The variable section's, of the screen this test opened.
  adds.at(-1)?.click();
  await flushPromises();

  expect(notify).toHaveBeenCalledWith(
    expect.objectContaining({
      message: 'Add at least one expense category before planning variable spending.',
    }),
  );
  expect(document.body.textContent).toContain('No variable expenses yet.');
});

test('apply sends the stored reserve lines back, so they are not wiped', () => {
  // Covers: KAL-BBD-007. The page edits no reserve line, and the API takes an absent
  // list as empty: the old page lost the reserves on every Apply.
  const stored = {
    ...empty.plan,
    income_lines: [{ name: 'Pensja', amount: '60000.00' }],
    reserves_lines: [{ name: 'Wakacje', amount: '3000.00' }],
  };
  const body = request(edited(stored));
  expect(body.reserves_lines).toEqual([{ name: 'Wakacje', amount: '3000.00' }]);
  expect(body.income_lines).toEqual([{ name: 'Pensja', amount: '60000.00' }]);
});
