// SPDX-License-Identifier: AGPL-3.0-or-later
/** How the annual review writes a per cent in its field, and reads one back. */
import { currentLanguage } from '../../../i18n';
import { readAmount } from '../../../money';

/** `10.00` as `10`, `-2.50` as `-2,5` in Polish: Intl formats the text itself. */
export function pctText(pct: string): string {
  if (!/^-?\d+(\.\d+)?$/.test(pct)) return pct;
  const format = new Intl.NumberFormat(currentLanguage(), {
    maximumFractionDigits: 2,
    useGrouping: false,
  });
  return format.format(pct as `${number}`);
}

/** What was typed, as the API takes it; empty is no change. The API refuses the rest. */
export function readPct(text: string): string {
  const typed = readAmount(text.replace('%', ''));
  return typed === '' ? '0' : typed;
}
