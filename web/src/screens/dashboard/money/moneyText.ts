// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * How the dashboard's money widgets write their figures, as `dashboard_widgets/helpers.py`
 * did. Nothing is worked out here: the figures, their direction and every rounding come
 * from the API; this only writes them.
 */
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';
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

const ARROW: Readonly<Record<Trend, string>> = { up: '▲', down: '▼', flat: '' };

const SIGNED = new Intl.NumberFormat('en-US', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
  signDisplay: 'exceptZero',
});

function signed(text: string): string {
  return /^-?\d+(\.\d+)?$/.test(text) ? SIGNED.format(text as `${number}`) : text;
}

/** `1 Dec 2026`, as the old card wrote the day it compares with. */
function referenceText(iso: string): string {
  const [year = '', month = '', day = ''] = iso.split('-');
  return t('dashboard_widgets.kpi_vs_date', {
    day: Number(day),
    month: shortMonth(Number(month)),
    year,
  });
}

/**
 * `▲ +1,000.00 PLN (+31.75%)` and `vs. 1 Dec 2026`, apart: artboard `1c` tones and
 * weights the change and mutes the day it is measured from. As the old card wrote it,
 * a fall is its arrow and a figure without a sign (`▼ 250.00 PLN (-3.10%)`), and a
 * change of 0 has no percent. `null` when there is nothing to compare with.
 */
export function deltaParts(
  delta: Delta | null,
  currency: string,
): { change: string; reference: string; trend: Trend } | null {
  if (delta === null) return null;
  const magnitude = figuresText(delta.absolute.replace(/^-/, ''));
  const plus = delta.trend === 'up' ? '+' : '';
  const amount = `${ARROW[delta.trend]} ${plus}${magnitude} ${currency}`.trim();
  const share =
    delta.percent === null || delta.trend === 'flat' ? '' : ` (${signed(delta.percent)}%)`;
  return {
    change: `${amount}${share}`,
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
