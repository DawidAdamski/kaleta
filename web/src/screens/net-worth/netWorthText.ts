// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * How the Net Worth page writes its figures, months and file: as `views/net_worth.py`
 * did, the figures grouped with spaces. Every amount is the API's; nothing is added.
 */
import type { components } from '../../generated/api';
import { currentLanguage, t, type MessageKey } from '../../i18n';
import { figuresText, signedFiguresText } from '../../money';
import type { CsvFile } from '../reports/csv';

type Sheet = components['schemas']['NetWorthSheetResponse'];
type Line = components['schemas']['NetWorthAccountLine'];
type AccountType = Line['type'];
type AssetType = components['schemas']['NetWorthPhysicalAsset']['type'];

/** `47 218.40`: a figure in a list, its currency said once on the card. */
export function plainText(amount: string): string {
  return figuresText(amount).replace(/,/g, ' ');
}

/** `47 218.40 PLN`. */
export function sheetMoney(amount: string, currency: string): string {
  return `${plainText(amount)} ${currency}`;
}

const WHOLE = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 });

/** `116 218`: a share of the bar in whole units, as artboard `3b` keys it. */
export function wholeText(amount: string): string {
  return WHOLE.format(amount as `${number}`).replace(/,/g, ' ');
}

/** `+2 410.00`, or a dash when there is nothing to compare with. */
export function deltaText(amount: string | null): string {
  return amount === null ? '—' : signedFiguresText(amount);
}

/**
 * The headline as two halves, `128 940` and `.00 PLN`: at 60px the grosze are the
 * least interesting part of the page, so they are set apart and muted.
 */
export function headline(amount: string, currency: string): { whole: string; rest: string } {
  const [whole = '', cents = '00'] = plainText(amount).split('.');
  return { whole, rest: `.${cents} ${currency}` };
}

/**
 * An account row's figure, bare: the card's total names the currency once. One in
 * another currency says its own and what it is worth here.
 */
export function lineText(line: Line, currency: string): string {
  if (!line.converted) return plainText(line.amount);
  return `${sheetMoney(line.amount, line.currency)} ≈ ${sheetMoney(line.amount_in_default, currency)}`;
}

const ACCOUNT_TYPES: Readonly<Record<AccountType, MessageKey>> = {
  checking: 'accounts.checking',
  savings: 'accounts.savings',
  cash: 'accounts.cash',
  credit: 'accounts.credit',
};

export function accountTypeText(type: AccountType): string {
  return t(ACCOUNT_TYPES[type]);
}

export const ASSET_TYPES: Readonly<Record<AssetType, MessageKey>> = {
  real_estate: 'net_worth.real_estate',
  vehicle: 'net_worth.vehicle',
  valuables: 'net_worth.valuables',
  other: 'net_worth.other',
};

export function assetTypeText(type: AssetType): string {
  return t(ASSET_TYPES[type]);
}

/**
 * A month on the chart's axis: `Sep 25` where a year starts and at both ends of the
 * line, the month alone between them, as artboard `3b` writes them.
 */
export function monthLabel(year: number, month: number, end: boolean): string {
  const date = new Date(year, month - 1, 1);
  const name = new Intl.DateTimeFormat(currentLanguage(), { month: 'short' }).format(date);
  return end || month === 1 ? `${name} ${String(year % 100).padStart(2, '0')}` : name;
}

/**
 * The sheet as a CSV file: every line the totals add up, so that the amounts of
 * each side add up to that side's total. A liability is the amount owed.
 */
export function sheetCsv(sheet: Sheet): CsvFile {
  const side = (asset: boolean): string => t(asset ? 'reports_lib.asset' : 'reports_lib.liability');
  const account = t('net_worth.csv_account');
  return {
    name: 'net_worth_statement.csv',
    header: [
      t('common.name'),
      t('net_worth.csv_kind'),
      t('net_worth.csv_side'),
      t('net_worth.csv_amount', { currency: sheet.default_currency }),
    ],
    rows: [
      ...sheet.assets.map((a) => [a.name, account, side(true), a.amount_in_default]),
      ...sheet.liabilities.map((a) => [a.name, account, side(false), a.amount_in_default]),
      ...sheet.physical_assets.map((a) => [
        a.name,
        t('net_worth.csv_physical'),
        side(true),
        a.value,
      ]),
      ...sheet.investments.map((i) => [
        i.name,
        t('net_worth.csv_investment'),
        side(true),
        i.value_in_default,
      ]),
    ],
  };
}
