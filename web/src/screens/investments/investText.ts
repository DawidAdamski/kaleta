// SPDX-License-Identifier: AGPL-3.0-or-later
/** How the Investments page writes its figures, as `views/investments.py` did. */
import type { components } from '../../generated/api';
import type { MessageKey } from '../../i18n';
import { figuresText, readAmount, signedFiguresText } from '../../money';

export type Kind = components['schemas']['InstrumentKind'];

/** The kinds in the order of the old select, each with its name. */
export const KINDS: readonly { readonly value: Kind; readonly key: MessageKey }[] = [
  { value: 'etf', key: 'investments.kind_etf' },
  { value: 'stock', key: 'investments.kind_stock' },
  { value: 'bond', key: 'investments.kind_bond' },
  { value: 'fund', key: 'investments.kind_fund' },
  { value: 'other', key: 'investments.kind_other' },
];

/** `4 200.00 PLN`: two places, thousands apart by a space. */
export function moneyText(amount: string, currency: string): string {
  return `${figuresText(amount).replace(/,/g, ' ')} ${currency}`;
}

/** `+300.00 PLN`, `-49.40 PLN`, and `0.00 PLN` with no sign. */
export function signedMoneyText(amount: string, currency: string): string {
  return `${signedFiguresText(amount)} ${currency}`;
}

/** The colour of a gain: a loss is money out, anything else money in. */
export function gainTone(amount: string): string {
  return amount.startsWith('-') ? 'k-amount--out' : 'k-amount--in';
}

/** `+12.61%`: the API's percentage with its sign. */
export function percentText(percent: string): string {
  return `${percent.startsWith('-') ? percent : `+${percent}`}%`;
}

/** Units or a price as typed into a field, without the zeros the column adds: `10`, `2.5`. */
export function plainNumber(number: string): string {
  if (!number.includes('.')) return number;
  const trimmed = number.replace(/0+$/, '').replace(/\.$/, '');
  return trimmed === '' || trimmed === '-' ? '0' : trimmed;
}

/** What was typed into a field of units or a price, as the API takes it: `1 234,5` is 1234.5. */
export function readNumber(text: string): string {
  return readAmount(text);
}
