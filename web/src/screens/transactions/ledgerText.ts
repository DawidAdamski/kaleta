// SPDX-License-Identifier: AGPL-3.0-or-later
/** How the ledger writes what the API gives it: dates, bands, nets. Nothing is computed. */
import type { components } from '../../generated/api';
import { t, tPlural, type MessageKey } from '../../i18n';
import { figuresText, signedFiguresText } from '../../money';

type Row = components['schemas']['LedgerRow'];
type Group = components['schemas']['LedgerGroup'];
type CurrencyNet = components['schemas']['CurrencyNet'];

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

/** Beside a day number a month is genitive in Polish: `29 czerwca`. */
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

/** The parts of an ISO date, as written: `2026-07-03`. */
function parts(iso: string): { year: string; month: number; day: number } {
  return { year: iso.slice(0, 4), month: Number(iso.slice(5, 7)), day: Number(iso.slice(8, 10)) };
}

/** `03.07`, the narrow date column's (`TransactionService.short_date`). */
export function shortDate(iso: string): string {
  return `${iso.slice(8, 10)}.${iso.slice(5, 7)}`;
}

function dayAndMonth(iso: string, withMonth: boolean): string {
  const { month, day } = parts(iso);
  const name = MONTHS_OF[month - 1];
  return withMonth && name !== undefined ? `${day} ${t(name)}` : String(day);
}

/** "Week 27 · 29 June – 5 July 2026", or "July 2026": the band's heading. */
export function bandLabel(group: Group, grouping: 'week' | 'month'): string {
  const start = parts(group.start);
  if (grouping === 'month') {
    const month = MONTHS[start.month - 1];
    return t('transactions.group_month_label', {
      month: month === undefined ? '' : t(month),
      year: start.year,
    });
  }
  const end = parts(group.end);
  return t('transactions.group_week_label', {
    week: group.index ?? '',
    start: dayAndMonth(group.start, start.month !== end.month),
    end: `${dayAndMonth(group.end, true)} ${end.year}`,
  });
}

/** `-2 840.13 PLN · +20.00 EUR`; one figure per currency, never one sum. */
export function netsText(nets: readonly CurrencyNet[]): string {
  return nets.map((entry) => `${signedFiguresText(entry.net)} ${entry.currency}`).join(' · ');
}

/** When a planned row falls, in words: "Today", "Tomorrow", "In 3 days". */
export function upcomingText(daysAhead: number): string {
  if (daysAhead <= 0) return t('transactions.upcoming_today');
  if (daysAhead === 1) return t('transactions.upcoming_tomorrow');
  return tPlural('transactions.upcoming_in_days', daysAhead, { days: daysAhead });
}

/**
 * The tone of a row's figure. The colour follows the type (a transfer is neither money
 * in nor out, so it is in ink-2), and a figure written without a sign moved nothing
 * (KAL-TXN-017).
 */
export function amountTone(row: Pick<Row, 'amount' | 'type'>): string {
  const signed = /^[+-]/.test(signedFiguresText(row.amount));
  if (!signed) return 'k-amount--neutral';
  // Money moved, but between the family's own accounts: ink-2, as `2a` draws it.
  if (row.type === 'transfer') return 'k-ink-2';
  return row.type === 'income' ? 'k-amount--in' : 'k-amount--out';
}

/** The split lines, for the tooltip of a split row: `60.00 Zakupy · 40.00 Kawiarnia`. */
export function splitSummary(row: Pick<Row, 'splits'>): string {
  return row.splits
    .map((line) => `${figuresText(line.amount)} ${line.category?.name ?? '—'}`)
    .join(' · ');
}

/** The tone of a total, which has no type: only a direction, or none at zero. */
export function netTone(net: string): string {
  const text = signedFiguresText(net);
  if (text.startsWith('+')) return 'k-amount--in';
  return text.startsWith('-') ? 'k-amount--out' : 'k-amount--neutral';
}
