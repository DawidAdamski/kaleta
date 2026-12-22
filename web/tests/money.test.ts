// SPDX-License-Identifier: AGPL-3.0-or-later
import { mount } from '@vue/test-utils';
import { QInput, Quasar } from 'quasar';
import { nextTick } from 'vue';
import { beforeEach, expect, test } from 'vitest';
import AmountField from '../src/components/AmountField.vue';
import { loadLanguage, tParts } from '../src/i18n';
import { amountText, countText, moneyText, readAmount, sameAmount } from '../src/money';

beforeEach(async () => {
  await loadLanguage('pl');
});

test.each([
  ['1234.50', 'PLN', '1,234.50 PLN'],
  ['-1500.00', 'EUR', '-1,500.00 EUR'],
  ['0.00', 'JPY', '0.00 JPY'],
  // A double cannot hold this one; the string is formatted digit by digit.
  ['90071992547409931234.56', 'PLN', '90,071,992,547,409,931,234.56 PLN'],
])('%s %s is shown as %s', (amount, currency, shown) => {
  expect(moneyText(amount, currency)).toBe(shown);
});

const SAME_IN_BOTH: [typed: string, sent: string][] = [
  ['1234.50', '1234.50'],
  ['1234,5', '1234.5'],
  ['1 234,50', '1234.50'],
  ['1\u00a0234\u202f567,89', '1234567.89'],
  ['1.234,50', '1234.50'],
  ['1,234.50', '1234.50'],
  ['1,234,567', '1234567'],
  ['1.234.567', '1234567'],
  ['1.234.567,891', '1234567.891'],
  ['  -50 ', '-50'],
  ['\u2212 50,00', '-50.00'],
  ['7.126', '7.126'],
  ['0,126', '0.126'],
  ['12,3456', '12.3456'],
  ['5,', '5'],
  [',5', '0.5'],
  ['', ''],
];
/** Sent as typed, for the API to refuse. None of them is a number to Python either. */
const REFUSED = [
  '1.234.50',
  '1,234,50',
  '12 50',
  '1 23',
  '1,23,456',
  '5 zł',
  '-',
  ',',
  '1-2',
  'abc',
];

test.each(['pl', 'en'])('in %s an amount is read as written, or not at all', async (language) => {
  await loadLanguage(language);
  for (const [typed, sent] of SAME_IN_BOTH)
    expect([typed, readAmount(typed)]).toEqual([typed, sent]);
  for (const typed of REFUSED) expect(readAmount(typed)).toBe(typed);
});

test('one comma before three digits is decimal in Polish and refused in English', async () => {
  expect(readAmount('1,234')).toBe('1.234');
  await loadLanguage('en');
  expect(readAmount('1,234')).toBe('1,234');
});

test('a field shows the decimal sign of the language, and what it shows is read back', async () => {
  expect(amountText('985891.40')).toBe('985891,40');
  expect(readAmount(amountText('-1234.50'))).toBe('-1234.50');
  await loadLanguage('en');
  expect(amountText('985891.40')).toBe('985891.40');
  expect(readAmount(amountText('-1234.50'))).toBe('-1234.50');
});

test('amounts are the same to the grosz', () => {
  expect(sameAmount('850', '850.00')).toBe(true);
  expect(sameAmount('850.004', '850.00')).toBe(true);
  expect(sameAmount('-0.00', '0')).toBe(true);
  expect(sameAmount('850.01', '850.00')).toBe(false);
  expect(sameAmount('', '0.00')).toBe(false);
});

function field(amount: string, signed = false) {
  const wrapper = mount(AmountField, {
    props: {
      modelValue: amount,
      signed,
      'onUpdate:modelValue': (now: string) => wrapper.setProps({ modelValue: now }),
    },
    attrs: { label: 'Saldo' },
    global: { plugins: [Quasar] },
  });
  const input = wrapper.get('input');
  async function leave(): Promise<void> {
    wrapper.getComponent(QInput).vm.$emit('blur', new Event('blur'));
    await nextTick();
  }
  return { wrapper, input, leave, shown: () => input.element.value };
}

test('the field sends a dot, keeps what is being typed, and tidies it on leaving', async () => {
  const { wrapper, input, leave, shown } = field('850.00');
  expect(shown()).toBe('850,00');
  await input.setValue('1 234,567');
  expect([shown(), wrapper.props('modelValue')]).toEqual(['1 234,567', '1234.567']);
  await leave();
  expect(shown()).toBe('1234,57');
});

test('a text that is no amount stays, for the member to correct', async () => {
  const { wrapper, input, leave, shown } = field('850.00');
  await input.setValue('12 50');
  await leave();
  expect([shown(), wrapper.props('modelValue')]).toEqual(['12 50', '12 50']);
  await wrapper.setProps({ modelValue: '3.00' });
  await nextTick();
  expect(shown()).toBe('3,00');
});

test('only an amount that may be negative gives up the keypad without a minus sign', () => {
  expect(field('1').input.attributes('inputmode')).toBe('decimal');
  expect(field('1', true).input.attributes('inputmode')).toBe('text');
});

test('a count is grouped with spaces, as the ledger groups its figures', () => {
  expect(countText(7)).toBe('7');
  expect(countText(1284)).toBe('1 284');
  expect(countText(1234567)).toBe('1 234 567');
});

test('a text is cut at its values, so a template can set them apart', async () => {
  await loadLanguage('en');
  expect(tParts('transactions.showing')).toEqual([
    { text: 'Showing ' },
    { param: 'from' },
    { text: '–' },
    { param: 'to' },
    { text: ' of ' },
    { param: 'total' },
  ]);
});
