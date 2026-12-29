// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * How the Credit Calculator writes what `POST /credit/simulation` answers, as
 * `views/credit_calculator.py` did. Every amount and count is the API's; here they
 * are only put into words.
 */
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { shortMonth } from '../reports/rates';

type Term = components['schemas']['LoanTerm'];

/** `30y`, or `2y 6m` with months over. */
export function termText(term: Term): string {
  return term.months === 0
    ? t('credit_calculator.term_years', { years: term.years })
    : t('credit_calculator.term_years_months', { years: term.years, months: term.months });
}

/**
 * How much sooner the overpayment ends the loan: `9y 2m`, or `10 months` within a year.
 * The sentence around it says "earlier"; the NiceGUI page said it twice.
 */
export function earlierText(saved: Term, months: number): string {
  return saved.years === 0 ? t('credit_calculator.time_months', { months }) : termText(saved);
}

/** `Dec 2026`, the month of a schedule's row, from its first day (`2026-12-01`). */
export function monthText(iso: string): string {
  const [year, month] = iso.split('-');
  return `${shortMonth(Number(month))} ${year ?? ''}`;
}
