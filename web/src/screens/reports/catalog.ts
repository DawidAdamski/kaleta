// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The ready-made reports the library lists, in its order: where each lives, what it
 * is called, and its icon and colour. It follows every merge the owner decided: the
 * cash-flow statement is part of the income statement now (its old address leads
 * there), and the net-worth statement is listed until it moves into Net Worth.
 */
import type { MessageKey } from '../../i18n';

export interface CatalogEntry {
  readonly path: string;
  readonly title: MessageKey;
  readonly description: MessageKey;
  readonly icon: string;
  /** A Quasar colour, as the old library drew the icon. */
  readonly colour: string;
}

export const REPORTS: readonly CatalogEntry[] = [
  {
    path: '/reports/income-statement',
    title: 'reports_lib.income_statement',
    description: 'reports_lib.income_statement_desc',
    icon: 'receipt_long',
    colour: 'primary',
  },
  {
    path: '/reports/budget-variance',
    title: 'reports_lib.budget_variance',
    description: 'reports_lib.budget_variance_desc',
    icon: 'rule',
    colour: 'orange-7',
  },
  {
    path: '/reports/savings-rate',
    title: 'reports_lib.savings_rate',
    description: 'reports_lib.savings_rate_desc',
    icon: 'savings',
    colour: 'green-7',
  },
  {
    path: '/reports/spending-by-category',
    title: 'reports_lib.spending_by_category',
    description: 'reports_lib.spending_by_category_desc',
    icon: 'donut_large',
    colour: 'purple-7',
  },
  {
    path: '/reports/top-merchants',
    title: 'reports_lib.top_merchants',
    description: 'reports_lib.top_merchants_desc',
    icon: 'storefront',
    colour: 'teal-7',
  },
  {
    path: '/reports/yoy',
    title: 'reports_lib.yoy',
    description: 'reports_lib.yoy_desc',
    icon: 'compare_arrows',
    colour: 'indigo-7',
  },
  {
    path: '/reports/ytd-summary',
    title: 'reports_lib.ytd_summary',
    description: 'reports_lib.ytd_summary_desc',
    icon: 'today',
    colour: 'cyan-7',
  },
  {
    path: '/reports/largest-transactions',
    title: 'reports_lib.largest_transactions',
    description: 'reports_lib.largest_transactions_desc',
    icon: 'format_list_numbered',
    colour: 'pink-7',
  },
  {
    path: '/reports/net-worth-statement',
    title: 'reports_lib.net_worth_statement',
    description: 'reports_lib.net_worth_statement_desc',
    icon: 'account_balance',
    colour: 'deep-purple-7',
  },
  {
    path: '/reports/money-flow',
    title: 'reports_lib.money_flow',
    description: 'reports_lib.money_flow_desc',
    icon: 'account_tree',
    colour: 'teal-7',
  },
];

export const BUILDER_PATH = '/reports/builder';
