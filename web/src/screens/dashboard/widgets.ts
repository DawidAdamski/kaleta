// SPDX-License-Identifier: AGPL-3.0-or-later
import type { Component } from 'vue';

/**
 * The dashboard's widgets, by the ids of `views/dashboard_widgets/registry.py`. Each is
 * a component with the props `cols` and `rows`, which loads its own data and shows its
 * own loading and failure, so that a slow one holds up no other. One entry a line,
 * sorted by id.
 */
export const widgets: Readonly<Record<string, () => Promise<Component>>> = {
  budget_variance_month: () => import('./widgets/BudgetVarianceMonth.vue'),
  largest_transactions: () => import('./widgets/LargestTransactions.vue'),
  quick_actions: () => import('./widgets/QuickActions.vue'),
  recent_transactions: () => import('./widgets/RecentTransactions.vue'),
  top_merchants: () => import('./widgets/TopMerchants.vue'),
  upcoming_planned: () => import('./widgets/UpcomingPlanned.vue'),
  wizard_actions: () => import('./widgets/WizardActions.vue'),
};
