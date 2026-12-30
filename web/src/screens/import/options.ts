// SPDX-License-Identifier: AGPL-3.0-or-later
/** The pickers' options, as the old page wrote them: an account with its currency. */
import type { components } from '../../generated/api';

export interface AccountOption {
  readonly label: string;
  readonly value: number;
  readonly currency: string;
}

export interface CategoryOption {
  readonly label: string;
  readonly value: number;
}

export function accountOptions(
  accounts: readonly components['schemas']['AccountActivityResponse'][],
): AccountOption[] {
  return accounts.map((a) => ({
    label: `${a.name} (${a.currency})`,
    value: a.id,
    currency: a.currency,
  }));
}

export function categoryOptions(
  categories: readonly components['schemas']['CategoryOption'][],
  type: components['schemas']['CategoryType'],
): CategoryOption[] {
  return categories.filter((c) => c.type === type).map((c) => ({ label: c.label, value: c.id }));
}
