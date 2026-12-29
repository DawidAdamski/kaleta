// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * How the savings rate, year over year and the year-to-date summary write a per cent
 * and a month. The rates come from the API as text (`25.0000`); nothing is worked
 * out here, the text is only rounded for reading.
 */
import { t, type MessageKey } from '../../i18n';

function isNumber(text: string): text is `${number}` {
  return /^-?\d+(\.\d+)?$/.test(text);
}

function fixed(pct: string, digits: number): string {
  const format = new Intl.NumberFormat('en-US', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
    useGrouping: false,
  });
  return isNumber(pct) ? format.format(pct) : pct;
}

/** `25.0%`, as the old pages wrote a rate, and a dash for none (a month without income). */
export function rateText(pct: string | null | undefined): string {
  return pct === null || pct === undefined ? '—' : `${fixed(pct, 1)}%`;
}

/** A rate in a CSV file as the old pages wrote it, `25.0%`, and empty for none. */
export function rateCell(pct: string | null | undefined): string {
  return pct === null || pct === undefined ? '' : rateText(pct);
}

/** A rate in the year-to-date CSV file: `25.00`, and empty for none. */
export function rateFigure(pct: string | null | undefined): string {
  return pct === null || pct === undefined ? '' : fixed(pct, 2);
}

/** `Jul`; `month` counts from 1. */
export function shortMonth(month: number): string {
  return t(`common.month_short_${month}` as MessageKey);
}

/** `2025-07`, as a CSV file names a month. */
export function monthCode(year: number, month: number): string {
  return `${year}-${String(month).padStart(2, '0')}`;
}
