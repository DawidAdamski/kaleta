// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The transfer review under an import's summary: a refusal is said in the panel,
 * not left as an empty card.
 */
import { flushPromises, mount } from '@vue/test-utils';
import { Notify, Quasar } from 'quasar';
import { beforeEach, expect, test, vi } from 'vitest';
import { connectApi } from '../src/api/client';
import { loadLanguage } from '../src/i18n';
import TransferReview from '../src/screens/import/TransferReview.vue';
import { mockFetch, refusal, session } from './support';

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: vi.fn(),
  path: () => '/import',
  leave: vi.fn(),
  reload: vi.fn(),
});

beforeEach(async () => {
  await loadLanguage('en');
});

const SPAN = 'The date range may span at most 800 days.';

const PAIR = {
  outgoing: { id: 1, date: '2026-03-02', description: 'Przelew', account_name: 'Konto' },
  incoming: { id: 2, date: '2026-03-02', description: 'Przelew', account_name: 'Oszczędności' },
  amount: '120.00',
  currency: 'PLN',
};

function mountReview() {
  return mount(TransferReview, {
    props: {
      window: { date_from: '2024-01-01', date_to: '2026-06-30' },
      pairingDays: 3,
      tolerance: '0.00',
    },
    attachTo: document.body,
    global: { plugins: [[Quasar, { plugins: { Notify } }]] },
  });
}

test('suggestions the server refuses leave its words in the panel', async () => {
  mockFetch({
    '/api/v1/transfer-pairs/suggestions': refusal(422, 'validation_error', { message: SPAN }),
  });
  const wrapper = mountReview();
  await flushPromises();
  expect(wrapper.find('[data-transfer-refused]').text()).toBe(SPAN);
  expect(wrapper.find('[data-transfer-pair]').exists()).toBe(false);
  wrapper.unmount();
});

test('a refused Link all says why, and the pairs stay on screen', async () => {
  mockFetch({
    '/api/v1/transfer-pairs/suggestions': Response.json([PAIR]),
    '/api/v1/transfer-pairs/accept-all': refusal(422, 'validation_error', { message: SPAN }),
  });
  const wrapper = mountReview();
  await flushPromises();
  expect(wrapper.find('[data-transfer-refused]').exists()).toBe(false);
  await wrapper.find('[data-transfer-accept-all]').trigger('click');
  await flushPromises();
  expect(wrapper.find('[data-transfer-refused]').text()).toBe(SPAN);
  expect(wrapper.find('[data-transfer-pair="1-2"]').exists()).toBe(true);
  wrapper.unmount();
});
