// SPDX-License-Identifier: AGPL-3.0-or-later
/** How the plans are written: their cadence, their amounts, their price changes. Nothing is computed. */
import type { components } from '../../generated/api';
import { t } from '../../i18n';

type Frequency = components['schemas']['RecurrenceFrequency'];
type Kind = components['schemas']['TransactionType'];

/** How often a plan repeats, in words: "Monthly", or "every 2 × Weekly". */
export function repeats(frequency: Frequency, interval: number): string {
  const base = t(`planned.freq_${frequency}`);
  return interval === 1 ? base : `${t('planned.every')} ${interval} × ${base}`;
}

export const FREQUENCIES: readonly Frequency[] = [
  'once',
  'daily',
  'weekly',
  'biweekly',
  'monthly',
  'quarterly',
  'yearly',
];

function isNumber(text: string): text is `${number}` {
  return /^[+-]?\d+(\.\d+)?$/.test(text);
}

const SIGNED = new Intl.NumberFormat('en-US', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
  signDisplay: 'exceptZero',
});

/** An amount as the list of plans writes it, with its sign: `+7,200.00`, `-59.00`. */
export function signedListText(amount: string): string {
  return isNumber(amount) ? SIGNED.format(amount) : amount;
}

const PERCENT = new Intl.NumberFormat('en-US', {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
  signDisplay: 'exceptZero',
});

/** A change of price in per cent, with its sign: `+10.0`. */
export function changeText(percent: string): string {
  return isNumber(percent) ? PERCENT.format(percent) : percent;
}

/** The colour of an amount, by what the plan does with the money. */
export function amountTone(kind: Kind): string {
  if (kind === 'income') return 'k-amount--in';
  return kind === 'expense' ? 'k-amount--out' : 'k-amount--neutral';
}

/** The colour of the badge that names the type. */
export function kindColor(kind: Kind): string {
  if (kind === 'income') return 'positive';
  return kind === 'expense' ? 'negative' : 'info';
}
