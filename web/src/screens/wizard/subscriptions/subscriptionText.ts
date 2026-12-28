// SPDX-License-Identifier: AGPL-3.0-or-later
/** How the Subscriptions panel writes a cadence, a day and a distance in days. */
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';

type CadenceKind = components['schemas']['SubscriptionPanelItem']['cadence_kind'];

/** `Monthly`, `Yearly`, or `45d`: which it is, the API says. */
export function cadenceText(kind: CadenceKind, days: number): string {
  if (kind === 'monthly') return t('subscriptions.detector_cadence_monthly');
  if (kind === 'yearly') return t('subscriptions.detector_cadence_yearly');
  return t('subscriptions.cadence_days_short', { days });
}

/** `2026-12-28` as `28.12.2026`, as the old page wrote a day. */
export function dayText(isoDate: string | null | undefined): string {
  if (!isoDate) return '—';
  const [year = '', month = '', day = ''] = isoDate.split('-');
  return `${day}.${month}.${year}`;
}

/** How far a renewal is: the API counts the days. */
export function daysAwayText(days: number): string {
  if (days <= 0) return t('subscriptions.renewals_today');
  if (days === 1) return t('subscriptions.renewals_tomorrow');
  return t('subscriptions.renewals_days_away', { days });
}
