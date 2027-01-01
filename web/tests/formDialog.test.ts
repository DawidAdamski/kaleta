// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { Quasar } from 'quasar';
import { afterEach, beforeEach, expect, test } from 'vitest';
import { h, ref } from 'vue';
import FormDialog from '../src/components/FormDialog.vue';
import { loadLanguage } from '../src/i18n';

beforeEach(async () => {
  await loadLanguage('en');
});

afterEach(() => {
  document.body.innerHTML = '';
});

test('while its save runs the dialog cannot be cancelled', async () => {
  let answer: (saved: boolean) => void = () => undefined;
  const open = ref(true);
  const wrapper = mount(
    {
      setup: () => () =>
        h(FormDialog, {
          modelValue: open.value,
          'onUpdate:modelValue': (value: boolean) => (open.value = value),
          title: 'Example',
          save: () => new Promise<boolean>((resolve) => (answer = resolve)),
        }),
    },
    { attachTo: document.body, global: { plugins: [Quasar] } },
  );
  await flushPromises();
  const cancel = (): HTMLButtonElement | undefined =>
    [...document.querySelectorAll<HTMLButtonElement>('.q-dialog button')].find((button) =>
      button.textContent?.includes('Cancel'),
    );
  expect(cancel()?.disabled).toBe(false);

  document
    .querySelector('.q-dialog form')
    ?.dispatchEvent(new Event('submit', { cancelable: true }));
  await flushPromises();
  expect(cancel()?.disabled).toBe(true);
  cancel()?.click();
  await flushPromises();
  expect(open.value).toBe(true);

  answer(false);
  await flushPromises();
  expect(cancel()?.disabled).toBe(false);
  wrapper.unmount();
});
