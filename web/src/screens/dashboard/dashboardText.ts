// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, tPlural, translated } from '../../i18n';
import { figuresText } from '../../money';

/** "July 2026 · 3 days in" (`1c`): where in the month the figures stand, from the API's date. */
export function periodEyebrow(today: string): string {
  const [year = '', month = '', day = ''] = today.split('-');
  return tPlural('dashboard.period_eyebrow', Number(day), {
    month: translated(`common.month_of_${Number(month)}`) ?? month,
    year,
    day: Number(day),
  });
}

/** A widget's name, from the catalogue's key; its id when this build has no text for it. */
export function widgetTitle(widget: { readonly id: string; readonly title_key: string }): string {
  return translated(widget.title_key) ?? widget.id;
}

/** What a Watch figure reads when there is no answer to give. */
export const NO_FIGURE = '—';

export function watchMoney(amount: string | null): string {
  return amount === null ? NO_FIGURE : figuresText(amount);
}

export function watchRate(percent: string | null): string {
  return percent === null ? NO_FIGURE : `${percent}%`;
}

export function watchMonths(months: string | null): string {
  return months === null ? NO_FIGURE : t('dashboard.watch_months', { months });
}
