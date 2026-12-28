// SPDX-License-Identifier: AGPL-3.0-or-later
/** Words and pictures the funds pages share. What they say comes from the API. */
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';

type Schemas = components['schemas'];
type Kind = Schemas['ReserveFundKind'];
type Card = Schemas['ReserveFundCard'];

export const KIND_ICONS: Readonly<Record<Kind, string>> = {
  emergency: 'local_fire_department',
  irregular: 'build_circle',
  vacation: 'beach_access',
};

export const KINDS: readonly Kind[] = ['emergency', 'irregular', 'vacation'];

/** The theme's text colour for a fund's progress band: readable on the card. */
export const STATUS_TEXT: Readonly<Record<Schemas['FundProgressStatus'], string>> = {
  good: 'k-trend--pos',
  warning: 'k-trend--warn',
  bad: 'k-trend--neg',
};

/** Quasar's colour for a fund's progress band. */
export const STATUS_COLORS: Readonly<Record<Schemas['FundProgressStatus'], string>> = {
  good: 'positive',
  warning: 'amber-7',
  bad: 'negative',
};

/** A goal's pace line: reached, still due now, or what to save each month. */
export function goalPaceText(fund: Card): string | null {
  const date = fund.target_date ?? '';
  const amount = figuresText(fund.monthly_pace ?? '0');
  switch (fund.goal_state) {
    case 'reached':
      return t('safety_funds.goal_reached', { date });
    case 'due_now':
      return t('safety_funds.goal_due_now', { amount, date });
    case 'pace':
      return t('safety_funds.goal_pace', { amount, date });
    default:
      return null;
  }
}

/** The accounts money can come from or go to: any but the fund's own, by name. */
export function otherAccounts(
  accounts: readonly Schemas['AccountResponse'][],
  fund: { readonly backing_account_id?: number | null } | null,
): { value: number; label: string }[] {
  const alphabet = new Intl.Collator('pl');
  return accounts
    .filter((account) => account.id !== fund?.backing_account_id)
    .sort((a, b) => alphabet.compare(a.name, b.name))
    .map((account) => ({ value: account.id, label: account.name }));
}
