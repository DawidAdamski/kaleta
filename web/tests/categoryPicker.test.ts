// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { Quasar } from 'quasar';
import { beforeEach, expect, test } from 'vitest';
import CategoryPicker from '../src/components/CategoryPicker.vue';
import { loadLanguage } from '../src/i18n';

const options = [
  { id: 5, label: 'Transport', type: 'expense' as const },
  { id: 6, label: 'Transport → Ćwiczenia', type: 'expense' as const },
  { id: 7, label: 'Wynagrodzenie', type: 'income' as const },
];

beforeEach(async () => {
  await loadLanguage('pl');
});

function open(props: object = {}) {
  const picker = mount(CategoryPicker, {
    attachTo: document.body,
    props: { options, modelValue: null, ...props },
    global: { plugins: [[Quasar, {}]] },
  });
  return { picker, input: picker.get('input') };
}

async function type(input: ReturnType<typeof open>['input'], text: string): Promise<void> {
  await input.setValue(text);
  await new Promise((resolve) => setTimeout(resolve, 5));
  await flushPromises();
}

function offered(): string[] {
  return [...document.querySelectorAll('.q-menu .q-item')].map((item) => item.textContent.trim());
}

test('a part of the name or of the parent finds a category, in any case', async () => {
  const { picker, input } = open();
  expect(input.attributes('aria-label')).toBe('Kategoria');
  await type(input, 'ĆWICZ');
  expect(offered()).toEqual(['Transport → Ćwiczenia']);
  await type(input, 'transp');
  expect(offered()).toEqual(['Transport', 'Transport → Ćwiczenia']);
  await type(input, 'czynsz');
  expect(offered()).toEqual(['Brak danych']);
  picker.unmount();
});

test('a click picks the id, and the field shows the label', async () => {
  const { picker, input } = open();
  await type(input, 'ćwicz');
  document.querySelector<HTMLElement>('.q-menu .q-item')?.click();
  await flushPromises();
  expect(picker.emitted('update:modelValue')).toEqual([[6]]);
  await picker.setProps({ modelValue: 6 });
  expect(input.element.value).toBe('Transport → Ćwiczenia');
  picker.unmount();
});

test('with a type only its categories are offered', async () => {
  const { picker, input } = open({ type: 'income' });
  await type(input, 'n');
  expect(offered()).toEqual(['Wynagrodzenie']);
  picker.unmount();
});

test('only a clearable picker takes the choice back', async () => {
  const fixed = open({ modelValue: 5 });
  expect(fixed.picker.find('.q-field__focusable-action').exists()).toBe(false);
  fixed.picker.unmount();
  const { picker } = open({ modelValue: 5, clearable: true });
  await picker.get('.q-field__focusable-action').trigger('click');
  expect(picker.emitted('update:modelValue')).toEqual([[null]]);
  picker.unmount();
});

test('a category that is not offered shows as nothing, and is kept', () => {
  const { picker, input } = open({ modelValue: 99 });
  expect(input.element.value).toBe('');
  expect(picker.emitted('update:modelValue')).toBeUndefined();
  picker.unmount();
});

test('a refusal stands at the field', () => {
  const { picker } = open({ error: true, errorMessage: 'Kategoria jest wymagana.' });
  expect(picker.get('[role="alert"]').text()).toBe('Kategoria jest wymagana.');
  picker.unmount();
});
