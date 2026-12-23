// SPDX-License-Identifier: AGPL-3.0-or-later
/** How the Forecast page writes its dates and figures, as `views/forecast.py` did. */
import { t } from '../../i18n';
import { countText, figuresText, signedFiguresText } from '../../money';

/** `2026-09-14` as `14.09`: in a table of days the year says nothing. */
export function dayMonth(iso: string): string {
  const [, month, day] = iso.split('-');
  return `${day}.${month}`;
}

/** `2026-09-14` as `14.09.2026`. */
export function fullDate(iso: string): string {
  const [year, month, day] = iso.split('-');
  return `${day}.${month}.${year}`;
}

/** A figure in a grid of figures: `47 218.40`, the currency said once on the card. */
export function plainText(amount: string): string {
  return figuresText(amount).replace(/,/g, ' ');
}

/** `+5 157.60 zł`, and `0.00 zł` with no sign: nothing moved. */
export function signedMoneyText(amount: string | null): string {
  return amount === null ? '—' : t('forecast.money', { amount: signedFiguresText(amount) });
}

/** `+5 157.60`, bare as the figures beside it; a dash when there is no figure. */
export function signedPlainText(amount: string | null): string {
  return amount === null ? '—' : signedFiguresText(amount);
}

/** `±3 240`: half the interval at the horizon, in whole złoty, as artboard `3a` writes it. */
export function confidenceText(amount: string | null): string {
  return amount === null ? '—' : `±${countText(Math.round(Number(amount)))}`;
}
