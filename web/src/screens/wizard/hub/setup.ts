// SPDX-License-Identifier: AGPL-3.0-or-later
/** The four Setup cards: what each is, where it leads, and how it counts what is there. */
import { countText } from '../../../money';
import { t, tPlural, type MessageKey } from '../../../i18n';
import type { components } from '../../../generated/api';

type Setup = components['schemas']['SetupStatus'];
type StepKey = components['schemas']['SetupStepStatus']['key'];

export interface SetupCard {
  readonly key: StepKey;
  readonly icon: string;
  readonly title: MessageKey;
  readonly hint: MessageKey;
  readonly path: string;
  /** What the way in says once the step is done: the import is never finished. */
  readonly doneAction: MessageKey;
  readonly counted: (setup: Setup) => string;
}

export const SETUP_CARDS: readonly SetupCard[] = [
  {
    key: 'institution',
    icon: 'account_balance',
    title: 'wizard.setup_institution',
    hint: 'wizard.setup_institution_hint',
    path: '/institutions',
    doneAction: 'wizard.setup_edit',
    counted: (s) => tPlural('wizard.setup_institution_count', s.institutions),
  },
  {
    key: 'account',
    icon: 'account_balance_wallet',
    title: 'wizard.setup_account',
    hint: 'wizard.setup_account_hint',
    path: '/accounts',
    doneAction: 'wizard.setup_edit',
    counted: (s) => tPlural('wizard.setup_account_count', s.accounts),
  },
  {
    key: 'categories',
    icon: 'category',
    title: 'wizard.setup_categories',
    hint: 'wizard.setup_categories_hint',
    path: '/categories',
    doneAction: 'wizard.setup_edit',
    counted: (s) =>
      t('wizard.setup_categories_count', {
        expense: s.expense_categories,
        income: s.income_categories,
      }),
  },
  {
    key: 'import',
    icon: 'upload_file',
    title: 'wizard.setup_import',
    hint: 'wizard.setup_import_hint',
    path: '/import',
    doneAction: 'wizard.setup_import_more',
    counted: (s) =>
      tPlural('wizard.setup_import_count', s.transactions, { count: countText(s.transactions) }),
  },
];
