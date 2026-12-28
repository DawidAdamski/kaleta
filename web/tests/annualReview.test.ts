// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { connectApi } from '../src/api/client';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import CarryCard from '../src/screens/wizard/annual-review/CarryCard.vue';
import { bodyOf, mockFetch, refusal, session } from './support';

const CARRY = '/api/v1/annual-review/carry';
const row = (pct: string, next: string) => ({
  category_id: 7,
  name: 'Ubezpieczenia',
  planned: '1200.00',
  pct,
  next_amount: next,
});
const preview = (pct: string, next: string) =>
  Response.json({ year: 2025, next_year: 2026, rows: [row(pct, next)], replaces_plan: false });

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/wizard/annual-review',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('en');
});

async function change(input: HTMLInputElement, text: string): Promise<void> {
  input.value = text;
  input.dispatchEvent(new Event('input'));
  // Enter, as the field takes it: a blur in jsdom does not reach Quasar's handler.
  input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
  await flushPromises();
}

test('a refused per cent stands at its field, and the next change leaves it out', async () => {
  const sent = mockFetch({
    [CARRY]: [
      preview('0.00', '1200.00'),
      refusal(422, 'validation_error', {
        message_key: 'errors.annual_review.pct_range',
        params: { min: '-100', max: '1000' },
        field: 'adjustments.7',
      }),
      preview('10.00', '1320.00'),
    ],
  });
  mount(CarryCard, {
    props: { year: 2025 },
    attachTo: document.body,
    global: { plugins: [[Quasar, { plugins: { Notify } }]] },
  });
  await flushPromises();
  const input = document.querySelector<HTMLInputElement>('input[data-testid="anr-pct-7"]');
  if (input === null) throw new Error('no field');

  await change(input, '-150');
  expect(document.body.textContent).toContain('Enter a change from -100 to 1000 %.');

  await change(input, '10');
  const bodies = await Promise.all(sent.filter((one) => one.path === CARRY).map(bodyOf));
  expect(bodies.map((text) => JSON.parse(text).adjustments)).toEqual([
    {},
    { 7: '-150' },
    { 7: '10' },
  ]);
  expect(document.querySelector('[data-testid="anr-next-7"]')?.textContent?.trim()).toBe(
    '1,320.00',
  );
  expect(document.body.textContent).not.toContain('Enter a change from');
});
