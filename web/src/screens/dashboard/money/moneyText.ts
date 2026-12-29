// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * How the dashboard's money widgets write their figures, as `dashboard_widgets/helpers.py`
 * did. Nothing is worked out here: the figures, their direction and every rounding come
 * from the API; this only writes them.
 */
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText, signedListText } from '../../../money';
import { shortMonth } from '../../reports/rates';

type Delta = components['schemas']['BalanceDeltaResponse'];
type Trend = components['schemas']['Trend'];

/** A hero figure cut where its cents start: `64,648` and `.01`, the cents muted. */
export function heroParts(amount: string): { whole: string; cents: string } {
  const text = figuresText(amount);
  const at = text.lastIndexOf('.');
  return at === -1
    ? { whole: text, cents: '' }
    : { whole: text.slice(0, at), cents: text.slice(at) };
}

/** The colour of a change, by the direction the API gives it. */
export const TREND_CLASS: Readonly<Record<Trend, string>> = {
  up: 'k-trend--pos',
  down: 'k-trend--neg',
  flat: 'k-trend--neutral',
};

/** `since 1 Dec 2026`: the day the change is measured from. */
function referenceText(iso: string): string {
  const [year = '', month = '', day = ''] = iso.split('-');
  return t('dashboard_widgets.balance_since', {
    day: Number(day),
    month: shortMonth(Number(month)),
    year,
  });
}

/**
 * `+1,830.00 PLN` and `since 1 Dec 2026`, apart, as artboard `1c` writes them: the
 * change signed in the member's currency, toned and weighted, the day it is measured
 * from muted. A change of nothing has no sign. `null` when there is nothing to
 * compare with.
 */
export function deltaParts(
  delta: Delta | null,
  currency: string,
): { change: string; reference: string; trend: Trend } | null {
  if (delta === null) return null;
  return {
    change: `${signedListText(delta.absolute)} ${currency}`,
    reference: referenceText(delta.reference_date),
    trend: delta.trend,
  };
}

/** A width in percent, for a bar's `:style`. */
export function widthStyle(pct: string): { width: string } {
  return { width: `${pct}%` };
}

/** `12.3%` from the API's `12.3`, and a dash for none. */
export function pctText(pct: string | null): string {
  return pct === null ? '—' : `${pct}%`;
}
