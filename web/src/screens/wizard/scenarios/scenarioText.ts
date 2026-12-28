// SPDX-License-Identifier: AGPL-3.0-or-later
/** How the what-if panel writes its changes and figures, as `views/wizard_scenarios.py` did. */
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';

export type DeltaKind = components['schemas']['ScenarioDeltaKind'];
/** A change as the panel holds it: text, as the API takes it. */
export interface Delta {
  readonly kind: DeltaKind;
  readonly label: string;
  readonly start_date: string;
  readonly amount: string | null;
  readonly percent: string | null;
  readonly cadence: Cadence | null;
}

export const KINDS: readonly DeltaKind[] = ['income_change', 'one_off', 'recurring'];
/**
 * The cadences a new bill realistically arrives on. The API takes daily and weekly
 * too; offered here they invite a change of 700 events nobody reads.
 */
export const CADENCES = ['monthly', 'quarterly', 'yearly'] as const;
export type Cadence = (typeof CADENCES)[number];
/** The horizons offered, in months; the widest is the API's limit. */
export const HORIZONS = [3, 6, 12, 24] as const;

/** `-30%`, `+5%`: a percent as typed, with its sign. */
function percentText(percent: string): string {
  const value = Number(percent);
  return `${value > 0 ? '+' : ''}${value}%`;
}

/** The line under a change's name: what, how much, how often, from when. */
export function deltaSummary(delta: Delta): string {
  const value =
    delta.percent !== null ? percentText(delta.percent) : figuresText(delta.amount ?? '');
  const cadence = delta.cadence === null ? '' : t(`scenarios.cadence_${delta.cadence}`);
  return t(`scenarios.summary_${delta.kind}`, {
    value,
    date: delta.start_date,
    cadence: cadence.toLocaleLowerCase(),
  });
}

/** `12,345.00`, or a dash where there is no figure. */
export function figureOrDash(amount: string | null | undefined): string {
  return amount === null || amount === undefined ? '—' : figuresText(amount);
}

/** Months of runway, as the API rounds them: `21.4`. */
export function monthsOrDash(months: string | null | undefined): string {
  return months === null || months === undefined ? '—' : Number(months).toFixed(1);
}
