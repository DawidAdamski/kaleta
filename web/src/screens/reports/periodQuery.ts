// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The query of a report that takes any period: a month (`year`, `month`), a year
 * (`year`), or a range with both days included (`start`, `last`). The server works
 * out the days (`ReportWindow`); the page only says what the member picked.
 */
import type { ReportPeriod } from './period';

export type PeriodQuery =
  { year: number; month: number } | { year: number } | { start: string; last: string };

export function periodQuery(period: ReportPeriod | null): PeriodQuery {
  if (period === null) throw new Error('This report shows a period');
  switch (period.kind) {
    case 'month':
      return { year: period.year, month: period.month };
    case 'year':
      return { year: period.year };
    case 'range':
      return { start: period.start, last: period.end };
  }
}

/** The days of a report that only ever shows a range: `{ start, last }`. */
export function rangeQuery(period: ReportPeriod | null): { start: string; last: string } {
  if (period?.kind !== 'range') throw new Error('This report shows a range of days');
  return { start: period.start, last: period.end };
}
