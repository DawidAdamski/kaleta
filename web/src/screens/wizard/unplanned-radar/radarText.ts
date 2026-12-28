// SPDX-License-Identifier: AGPL-3.0-or-later
/** How the radar writes a rhythm and a list of days. */
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';

type Frequency = components['schemas']['RecurrenceFrequency'];

/** `Yearly` or `Every 4 months`: the API says which. */
export function cadenceText(frequency: Frequency, interval: number): string {
  if (frequency === 'yearly') return t('unplanned_radar.cadence_yearly');
  return t('unplanned_radar.cadence_monthly', { interval });
}

/** The days a cost was seen on, as the old page listed them. */
export function datesText(dates: readonly string[]): string {
  return t('unplanned_radar.occurrence_dates', { dates: dates.join(', ') });
}
