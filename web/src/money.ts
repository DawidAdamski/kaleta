// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * Money, as the API sends and takes it: a string such as `-1234.50`.
 *
 * Nothing here computes. `Intl.NumberFormat` formats the string itself, digit by
 * digit, so no amount becomes a floating-point number. Sums come from the API.
 */
import { currentLanguage } from './i18n';

const TWO_PLACES = { minimumFractionDigits: 2, maximumFractionDigits: 2 } as const;
/** The same in every language, as on every page of the app so far. */
const IN_LISTS = new Intl.NumberFormat('en-US', { ...TWO_PLACES, signDisplay: 'negative' });

function isAmount(text: string): text is `${number}` {
  return /^-?\d+(\.\d+)?$/.test(text);
}

/** For reading, where the currency is known or shown elsewhere: `1,234.50`. */
export function figuresText(amount: string): string {
  return isAmount(amount) ? IN_LISTS.format(amount) : amount;
}

const SIGNED = new Intl.NumberFormat('en-US', { ...TWO_PLACES, signDisplay: 'exceptZero' });

/**
 * A signed figure as the ledger writes it: `+9 240.00`, `-128.74`, and `0.00` with no
 * sign, for nothing moved (`TransactionService.format_net`, grouped with spaces).
 */
export function signedFiguresText(amount: string): string {
  return isAmount(amount) ? SIGNED.format(amount).replace(/,/g, ' ') : amount;
}

/**
 * A signed figure grouped with commas, as the dashboard's cards write it: `+1,234.50`,
 * `-128.74`, and `0.00` with no sign (`TransactionService.format_net`).
 */
export function signedListText(amount: string): string {
  return isAmount(amount) ? SIGNED.format(amount) : amount;
}

const COUNT = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 });

/** A count as the ledger writes one: `1 284`, grouped with spaces like its figures. */
export function countText(count: number): string {
  return COUNT.format(count).replace(/,/g, ' ');
}

/** For reading: `1,234.50 PLN`. */
export function moneyText(amount: string, currency: string): string {
  return `${figuresText(amount)} ${currency}`;
}

/** For editing: `1234,50` in Polish, `1234.50` in English. What is no amount stays as it is. */
export function amountText(amount: string): string {
  if (!isAmount(amount)) return amount;
  const inField = { ...TWO_PLACES, useGrouping: false, signDisplay: 'negative' } as const;
  return new Intl.NumberFormat(currentLanguage(), inField).format(amount);
}

/** Whether two texts are one amount, to the grosz: `850` and `850.00` are. */
export function sameAmount(a: string, b: string): boolean {
  return amountText(a) === amountText(b);
}

const GROUPED = /^\d{1,3}([ .,])\d{3}(?:\1\d{3})*$/;
/** `1.234` or `1,234`: one sign, which may stand for a decimal one or for thousands. */
const ONE_SIGN = /^\d{1,3}[.,]\d{3}$/;

/**
 * In a single `1,234` the comma is decimal for a Pole and marks the thousands for
 * an Englishman, so with an English page it is no amount. A single dot is always decimal.
 */
function isAmbiguous(digits: string): boolean {
  return /^[1-9]\d{0,2},\d{3}$/.test(digits) && amountText('0.50') === '0.50';
}

/** The digits before the decimal `sign`, plain or in groups of thousands. */
function wholeDigits(text: string, sign: string): string | undefined {
  if (/^\d*$/.test(text)) return text;
  const separator = GROUPED.exec(text)?.[1] ?? sign;
  return separator === sign ? undefined : text.replace(/\D/g, '');
}

function withDecimalDot(digits: string): string | undefined {
  if (GROUPED.test(digits) && !ONE_SIGN.test(digits)) return digits.replace(/\D/g, '');
  if (isAmbiguous(digits)) return undefined;
  const at = digits.search(/[.,]\d*$/);
  const end = at === -1 ? digits.length : at;
  const whole = wholeDigits(digits.slice(0, end), digits.charAt(end));
  const fraction = digits.slice(end + 1);
  if (whole === undefined || whole + fraction === '') return undefined;
  return `${whole || '0'}${fraction && `.${fraction}`}`;
}

/**
 * What a member typed or pasted, as the API takes it: `1 234,50`, `1.234,50`,
 * `1,234.50` and `1234,5` all are 1234.50. A text that is no amount, or could be
 * two, comes back as it was, for the API to refuse; it is never guessed at.
 */
export function readAmount(text: string): string {
  const written = text
    .replace(/\s/g, ' ')
    .replace(/[\u2212\u2013]/g, '-')
    .trim();
  const [, minus = '', digits = ''] = /^(-?) ?(.*)$/.exec(written) ?? [];
  const amount = withDecimalDot(digits);
  return amount === undefined ? written : minus + amount;
}
