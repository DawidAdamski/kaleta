// SPDX-License-Identifier: AGPL-3.0-or-later
/** How the Credit page writes its figures and picks its colours, as `views/credit.py` did. */
import type { components } from '../../generated/api';
import { currentLanguage } from '../../i18n';
import { fullDate } from '../forecast/forecastText';

type Status = components['schemas']['CreditStatus'];
type Level = components['schemas']['UtilizationLevel'];

/** The colour of a status chip. */
export const STATUS_COLOR: Readonly<Record<Status, string>> = {
  on_time: 'positive',
  grace: 'amber-7',
  overdue: 'negative',
};

/** The colour of a card's share used; the level is the API's. */
export const LEVEL_COLOR: Readonly<Record<Level, string>> = {
  low: 'positive',
  medium: 'amber-7',
  high: 'negative',
};

/** `0.2502` as `25%`. */
export function percentText(share: string): string {
  return new Intl.NumberFormat(currentLanguage(), {
    style: 'percent',
    maximumFractionDigits: 0,
  }).format(Number(share));
}

/** How full a bar is: a share above the whole fills it. */
export function barValue(share: string): number {
  return Math.min(Number(share), 1);
}

/** `14.09.2026`, and a dash for no date. */
export function dateText(iso: string | null | undefined): string {
  return iso ? fullDate(iso) : '—';
}

/** A whole number typed in a field; an empty field is 0, which the API refuses at it. */
export function wholeNumber(text: string | number): number {
  return Number(String(text).trim());
}
