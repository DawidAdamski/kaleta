// SPDX-License-Identifier: AGPL-3.0-or-later
/** How the accounts are laid out in groups. Their order inside a group is the API's. */
import type { components } from '../../generated/api';
import { t, type MessageKey } from '../../i18n';

export type Account = components['schemas']['AccountActivityResponse'];
export type Institution = components['schemas']['InstitutionResponse'];
export type Grouping = components['schemas']['BrowserSessionResponse']['accounts_group_by'];

export interface AccountGroup {
  /** The name under which the API keeps that the group is folded. */
  readonly key: string;
  readonly label: string;
  readonly icon: string;
  readonly accounts: readonly Account[];
}

type Look = Readonly<{ labelKey: MessageKey; icon: string }>;

/** Every type of account, in the order of the form. */
export const accountTypes: Readonly<Record<Account['type'], Look>> = {
  checking: { labelKey: 'accounts.checking', icon: 'account_balance_wallet' },
  savings: { labelKey: 'accounts.savings', icon: 'savings' },
  cash: { labelKey: 'accounts.cash', icon: 'payments' },
  credit: { labelKey: 'accounts.credit', icon: 'credit_card' },
};

export function typeLabel(type: Account['type']): string {
  return t(accountTypes[type].labelKey);
}

/** The order of `text_key` in `services/text_order.py`. */
const alphabet = new Intl.Collator('pl');

function groupOf(account: Account, by: Grouping, institution: Institution | undefined) {
  if (by === 'type') {
    const { icon } = accountTypes[account.type];
    return { key: `type:${account.type}`, label: typeLabel(account.type), icon };
  }
  return institution === undefined
    ? { key: 'institution:none', label: t('accounts.no_institution'), icon: 'folder_off' }
    : { key: `institution:${institution.id}`, label: institution.name, icon: 'account_balance' };
}

export function groupAccounts(
  accounts: readonly Account[],
  by: Grouping,
  institutions: ReadonlyMap<number, Institution>,
): AccountGroup[] {
  const groups = new Map<string, AccountGroup & { accounts: Account[] }>();
  for (const account of accounts) {
    const institution = institutions.get(account.institution_id ?? 0);
    const group = groupOf(account, by, institution);
    const known = groups.get(group.key) ?? { ...group, accounts: [] };
    known.accounts.push(account);
    groups.set(group.key, known);
  }
  return [...groups.values()].sort((a, b) => alphabet.compare(a.label, b.label));
}
