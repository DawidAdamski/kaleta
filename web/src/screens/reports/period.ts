// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The period a report shows, as its controls hold it. Nothing here knows a calendar:
 * where a period starts, the years on offer and whether a range is allowed come from
 * the API (`GET /reports/period`, and the report's own endpoint for a range).
 */
import type { components } from '../../generated/api';
import { t, type MessageKey } from '../../i18n';

export type PeriodKind = 'month' | 'year' | 'range';

export type ReportPeriod =
  | { readonly kind: 'month'; readonly year: number; readonly month: number }
  | { readonly kind: 'year'; readonly year: number }
  /** Both days included, as the member picked them. */
  | { readonly kind: 'range'; readonly start: string; readonly end: string };

export type PeriodOptions = components['schemas']['ReportPeriodResponse'];

/** Where a report opens: this month, this year, or this month up to today. */
export function firstPeriod(kind: PeriodKind, options: PeriodOptions): ReportPeriod {
  switch (kind) {
    case 'month':
      return { kind, year: options.year, month: options.month };
    case 'year':
      return { kind, year: options.year };
    case 'range':
      return { kind, start: options.start, end: options.end };
  }
}

/**
 * The same period in another kind, keeping the year it was on. A range starts again
 * where the API says, as the old pages' date fields did.
 */
export function periodAs(
  kind: PeriodKind,
  period: ReportPeriod,
  options: PeriodOptions,
): ReportPeriod {
  if (kind === period.kind) return period;
  const year = period.kind === 'range' ? options.year : period.year;
  if (kind === 'year') return { kind, year };
  if (kind === 'month')
    return { kind, year, month: period.kind === 'month' ? period.month : options.month };
  return firstPeriod(kind, options);
}

/** The month of a report that only ever shows one: its query, `{ year, month }`. */
export function monthQuery(period: ReportPeriod | null): { year: number; month: number } {
  if (period?.kind !== 'month') throw new Error('This report shows one month');
  return { year: period.year, month: period.month };
}

/** A whole ISO date, as a date field holds one; a half-typed one is not asked for. */
export function isWholeDate(text: string): boolean {
  return /^\d{4}-\d{2}-\d{2}$/.test(text);
}

export const MONTHS: readonly number[] = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12];

/** `March`; `month` counts from 1. */
export function monthName(month: number): string {
  return t(`payment_calendar.month_${month}` as MessageKey);
}
