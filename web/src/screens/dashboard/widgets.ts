// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The dashboard's widgets by their id (the ids of `views/dashboard_widgets/registry.py`
 * and of a stored layout). A widget is a component with the props `cols` and `rows`
 * and no other input; it loads its own data and shows its own loading and error state.
 * Each is loaded only when a layout names it. One entry per line, sorted by id.
 */
import { defineAsyncComponent, type Component } from 'vue';

export const WIDGETS: Readonly<Record<string, Component>> = {
  balance_card: defineAsyncComponent(() => import('./widgets/BalanceCard.vue')),
  cashflow_chart: defineAsyncComponent(() => import('./widgets/CashflowChart.vue')),
  credit_utilization: defineAsyncComponent(() => import('./widgets/CreditUtilization.vue')),
  month_card: defineAsyncComponent(() => import('./widgets/MonthCard.vue')),
  net_worth_trend: defineAsyncComponent(() => import('./widgets/NetWorthTrend.vue')),
  safe_to_spend: defineAsyncComponent(() => import('./widgets/SafeToSpend.vue')),
  savings_rate_trend: defineAsyncComponent(() => import('./widgets/SavingsRateTrend.vue')),
  ytd_summary: defineAsyncComponent(() => import('./widgets/YtdSummary.vue')),
};
