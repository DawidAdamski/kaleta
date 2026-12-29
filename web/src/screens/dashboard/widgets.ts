// SPDX-License-Identifier: AGPL-3.0-or-later
import type { Component } from 'vue';
import type { components } from '../../generated/api';

export type WidgetId = components['schemas']['DashboardWidgetId'];

/** A widget's component, loaded when the page first shows it. */
export type WidgetLoader = () => Promise<{ default: Component }>;

/**
 * The widgets the page can draw, by the id the API gives them.
 *
 * A widget is `widgets/<WidgetId>.vue` with the props `cols` and `rows` and no
 * other input. It loads its own data and shows its own loading and failure, so a
 * slow one never holds up the others. One entry per line, sorted by id, as
 * `'balance_card': () => import('./widgets/BalanceCard.vue'),`. A widget without an
 * entry is drawn as an empty card with its title.
 */
export const widgets: Partial<Record<WidgetId, WidgetLoader>> = {
  balance_card: () => import('./widgets/BalanceCard.vue'),
  budget_variance_month: () => import('./widgets/BudgetVarianceMonth.vue'),
  cashflow_chart: () => import('./widgets/CashflowChart.vue'),
  credit_utilization: () => import('./widgets/CreditUtilization.vue'),
  largest_transactions: () => import('./widgets/LargestTransactions.vue'),
  month_card: () => import('./widgets/MonthCard.vue'),
  net_worth_trend: () => import('./widgets/NetWorthTrend.vue'),
  quick_actions: () => import('./widgets/QuickActions.vue'),
  recent_transactions: () => import('./widgets/RecentTransactions.vue'),
  safe_to_spend: () => import('./widgets/SafeToSpend.vue'),
  savings_rate_trend: () => import('./widgets/SavingsRateTrend.vue'),
  top_merchants: () => import('./widgets/TopMerchants.vue'),
  upcoming_planned: () => import('./widgets/UpcomingPlanned.vue'),
  wizard_actions: () => import('./widgets/WizardActions.vue'),
  ytd_summary: () => import('./widgets/YtdSummary.vue'),
};
