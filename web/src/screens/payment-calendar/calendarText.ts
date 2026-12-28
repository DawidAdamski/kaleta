// SPDX-License-Identifier: AGPL-3.0-or-later
/** How the calendar writes what the API gives it: months, days, figures. Nothing is computed. */
import type { components } from '../../generated/api';
import { t, type MessageKey } from '../../i18n';
import { signedFiguresText } from '../../money';

type Day = components['schemas']['CalendarDayResponse'];
type Occurrence = components['schemas']['CalendarOccurrence'];

const MONTHS = [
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
] as const satisfies readonly MessageKey[];

/** Beside a day number a month is genitive in Polish: `14 grudnia`. */
const MONTHS_OF = [
  'common.month_of_1',
  'common.month_of_2',
  'common.month_of_3',
  'common.month_of_4',
  'common.month_of_5',
  'common.month_of_6',
  'common.month_of_7',
  'common.month_of_8',
  'common.month_of_9',
  'common.month_of_10',
  'common.month_of_11',
  'common.month_of_12',
] as const satisfies readonly MessageKey[];

/** The week's columns, Monday first, as the API counts `weekday`. */
export const WEEKDAYS = [
  'payment_calendar.wd_mon',
  'payment_calendar.wd_tue',
  'payment_calendar.wd_wed',
  'payment_calendar.wd_thu',
  'payment_calendar.wd_fri',
  'payment_calendar.wd_sat',
  'payment_calendar.wd_sun',
] as const satisfies readonly MessageKey[];

const WEEKDAYS_FULL = [
  'payment_calendar.wd_full_mon',
  'payment_calendar.wd_full_tue',
  'payment_calendar.wd_full_wed',
  'payment_calendar.wd_full_thu',
  'payment_calendar.wd_full_fri',
  'payment_calendar.wd_full_sat',
  'payment_calendar.wd_full_sun',
] as const satisfies readonly MessageKey[];

/** "December 2026". */
export function monthText(year: number, month: number): string {
  return `${t(MONTHS[month - 1] ?? MONTHS[0])} ${year}`;
}

/** The number of the day in an ISO date: `2026-12-14` is 14. */
export function dayNumber(date: string): number {
  return Number(date.slice(8, 10));
}

/** "14.12", as the strip and the panel's button write a date. */
export function shortDate(date: string): string {
  return `${date.slice(8, 10)}.${date.slice(5, 7)}`;
}

/** "Monday 14 December", the panel's heading. */
export function dayTitle(day: Day): string {
  return t('payment_calendar.day_title', {
    weekday: t(WEEKDAYS_FULL[day.weekday] ?? WEEKDAYS_FULL[0]),
    day: dayNumber(day.date),
    month: t(MONTHS_OF[Number(day.date.slice(5, 7)) - 1] ?? MONTHS_OF[0]),
  });
}

const PLAIN = new Intl.NumberFormat('en-US', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
  signDisplay: 'negative',
});
const WHOLE = new Intl.NumberFormat('en-US', {
  maximumFractionDigits: 0,
  signDisplay: 'exceptZero',
});

/** `1 234.50`, `-12.99`: a sign only below zero, thousands apart by a space. */
export function plainText(amount: string): string {
  return PLAIN.format(amount as `${number}`).replace(/,/g, ' ');
}

/**
 * What came in, always with its plus: `+0.00`, `+9 240.00`, as `3c` writes the sheet's
 * In and the month's In card. The ledger's own rule (`signedFiguresText`) leaves zero
 * unsigned, but In can only be zero or above, so its plus names the column.
 */
export function inText(amount: string): string {
  return `+${plainText(amount)}`;
}

/** `+210.00` or `-210.00`, or a bare `500.00` for money between one's own accounts. */
export function occurrenceText(occurrence: Pick<Occurrence, 'amount' | 'direction'>): string {
  return occurrence.direction === 'flat'
    ? plainText(occurrence.amount)
    : signedFiguresText(occurrence.amount);
}

/**
 * A day cell's figure: `+9 240`, `-23.99`. No pennies unless there are any: thirty-one
 * cells are read down a column, and `.00` on each is noise in a box nine pixels wide.
 */
export function cellText(amount: string): string {
  return /\.0*$/.test(amount)
    ? WHOLE.format(amount as `${number}`).replace(/,/g, ' ')
    : signedFiguresText(amount);
}

/** The colour of a figure by which way it moves money. */
export function toneClass(direction: Occurrence['direction'] | 'in' | 'out'): string {
  return { in: 'k-amount--in', out: 'k-amount--out', flat: 'k-amount--neutral' }[direction];
}

type Charge = components['schemas']['CalendarCharge'];

/** "monthly", "every 2 × weekly": a plan's cadence inside a line, so in lower case. */
function cadenceText(occurrence: Pick<Occurrence, 'frequency' | 'interval'>): string {
  const base = t(`planned.freq_${occurrence.frequency}`).toLowerCase();
  return occurrence.interval === 1
    ? base
    : `${t('planned.every').toLowerCase()} ${occurrence.interval} × ${base}`;
}

/** "PKO Konto Główne · Kredyt · monthly": where from, filed under what, how often. */
export function occurrenceLine(
  occurrence: Pick<Occurrence, 'account_name' | 'category_name' | 'frequency' | 'interval'>,
): string {
  return [occurrence.account_name, occurrence.category_name, cadenceText(occurrence)]
    .filter(Boolean)
    .join(' · ');
}

/**
 * "Revolut · renews monthly": the account its newest charge left from, and its step. A
 * month or a year is always one step (the API's `cadence_count` is 1 for them).
 */
export function chargeLine(
  charge: Pick<Charge, 'account_name' | 'cadence_unit' | 'cadence_count'>,
): string {
  const renews = {
    month: () => t('payment_calendar.renews_monthly'),
    year: () => t('payment_calendar.renews_yearly'),
    day: () => t('payment_calendar.renews_every_days', { count: charge.cadence_count }),
  }[charge.cadence_unit]();
  return [charge.account_name, renews].filter(Boolean).join(' · ');
}
