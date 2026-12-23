// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * How the Budgets page writes its figures, months and percentages. Nothing here
 * computes: amounts are the API's strings, formatted digit by digit (`money.ts`).
 */
import { currentLanguage, t, type MessageKey } from '../../i18n';

const SPACED = new Intl.NumberFormat('en-US', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
  signDisplay: 'negative',
});
const WHOLE = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 });

function isAmount(text: string | null | undefined): text is `${number}` {
  return text !== null && text !== undefined && /^-?\d+(\.\d+)?$/.test(text);
}

/** The decimal sign of the member's language: `.` in English, `,` in Polish. */
function decimalSign(): string {
  const parts = new Intl.NumberFormat(currentLanguage()).formatToParts(0.5);
  return parts.find((part) => part.type === 'decimal')?.value ?? '.';
}

/**
 * `1 400.00` in English and `1 400,00` in Polish: two places, thousands spaced, and
 * the decimal sign by the member's language — a locale rule, so the artboard's Polish
 * sample figures read with a comma and the English page with a point. A minus stays
 * the hyphen the ledger and every other figure of the app write (`money.ts`).
 */
export function figures(amount: string): string {
  if (!isAmount(amount)) return amount;
  const spaced = SPACED.format(amount).replace(/,/g, ' ');
  const sign = decimalSign();
  return sign === '.' ? spaced : spaced.replace('.', sign);
}

/** `1 400` on the plan grid, and `—` for a month with nothing (or 0) in it. */
export function whole(amount: string | null | undefined): string {
  if (!isAmount(amount) || /^-?0+(\.0+)?$/.test(amount)) return '—';
  return WHOLE.format(amount).replace(/,/g, ' ');
}

/** `93%` in the table; `∞` for spending without a plan, which the API sends as `null`. */
export function percent(value: number | null): string {
  return value === null ? '∞' : `${value.toFixed(0)}%`;
}

/**
 * `93.0%` (`93,0%` in Polish) on the Used stat card, which artboard `2b` gives one
 * decimal where the Total row under the table rounds to the whole (KAL-BUD-017).
 */
export function percentCard(value: number | null): string {
  return value === null ? '∞' : `${value.toFixed(1).replace('.', decimalSign())}%`;
}

const MONTH_KEYS: readonly MessageKey[] = [
  'payment_calendar.month_1',
  'payment_calendar.month_2',
  'payment_calendar.month_3',
  'payment_calendar.month_4',
  'payment_calendar.month_5',
  'payment_calendar.month_6',
  'payment_calendar.month_7',
  'payment_calendar.month_8',
  'payment_calendar.month_9',
  'payment_calendar.month_10',
  'payment_calendar.month_11',
  'payment_calendar.month_12',
];

const SHORT_KEYS: readonly MessageKey[] = [
  'budget_plan.jan',
  'budget_plan.feb',
  'budget_plan.mar',
  'budget_plan.apr',
  'budget_plan.may',
  'budget_plan.jun',
  'budget_plan.jul',
  'budget_plan.aug',
  'budget_plan.sep',
  'budget_plan.oct',
  'budget_plan.nov',
  'budget_plan.dec',
];

/** `July`; `month` counts from 1. */
export function monthName(month: number): string {
  return t(MONTH_KEYS[month - 1] ?? 'payment_calendar.month_1');
}

/** `Jul`, as the grid's header writes a month. */
export function monthShort(month: number): string {
  return t(SHORT_KEYS[month - 1] ?? 'budget_plan.jan');
}

export const MONTHS: readonly number[] = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12];

/** `2026-09-01` as `01.09`: the day and month a realization note names. */
export function dayMonth(isoDate: string): string {
  const [, month = '', day = ''] = isoDate.split('-');
  return `${day}.${month}`;
}

/** `01 Dec 2026` (`01 gru 2026`) in the member's language, for the range the Overview shows. */
export function dateText(isoDate: string): string {
  const [year = 0, month = 1, day = 1] = isoDate.split('-').map(Number);
  const parts = new Intl.DateTimeFormat(currentLanguage(), {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  }).formatToParts(new Date(year, month - 1, day));
  const part = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((one) => one.type === type)?.value ?? '';
  return `${part('day')} ${part('month')} ${part('year')}`;
}

/** Whether the API's amount has a minus sign: a remainder that is short is set in red. */
export function isNegative(amount: string): boolean {
  return amount.startsWith('-');
}
