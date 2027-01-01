// SPDX-License-Identifier: AGPL-3.0-or-later
import type { Component } from 'vue';
import type { MessageKey } from './i18n';

export interface Screen {
  /** Names the page on the tab and in the header. */
  readonly titleKey: MessageKey;
  readonly load: () => Promise<Component>;
}

/**
 * The ported screens, by path. The paths are those of `PORTED_PATHS` in
 * `src/kaleta/spa.py`, parameters written the same way (`/funds/{fund_id}`);
 * tests/screens.test.ts holds the two together.
 */
export const screens: Readonly<Record<string, Screen>> = {
  '/': {
    titleKey: 'dashboard.title',
    load: () => import('./screens/dashboard/DashboardScreen.vue'),
  },
  '/accounts': {
    titleKey: 'nav.accounts',
    load: () => import('./screens/accounts/AccountsScreen.vue'),
  },
  '/budgets': {
    titleKey: 'nav.budgets',
    load: () => import('./screens/budgets/BudgetsScreen.vue'),
  },
  '/categories': {
    titleKey: 'nav.categories',
    load: () => import('./screens/categories/CategoriesScreen.vue'),
  },
  '/credit': {
    titleKey: 'nav.credit',
    load: () => import('./screens/credit/CreditScreen.vue'),
  },
  '/credit-calculator': {
    titleKey: 'nav.credit_calculator',
    load: () => import('./screens/credit-calculator/CreditCalculatorScreen.vue'),
  },
  '/forecast': {
    titleKey: 'nav.forecast',
    load: () => import('./screens/forecast/ForecastScreen.vue'),
  },
  '/housekeeping': {
    titleKey: 'nav.housekeeping',
    load: () => import('./screens/housekeeping/HousekeepingScreen.vue'),
  },
  '/import': {
    titleKey: 'import.title',
    load: () => import('./screens/import/ImportScreen.vue'),
  },
  '/institutions': {
    titleKey: 'nav.institutions',
    load: () => import('./screens/institutions/InstitutionsScreen.vue'),
  },
  '/investments': {
    titleKey: 'nav.investments',
    load: () => import('./screens/investments/InvestmentsScreen.vue'),
  },
  '/net-worth': {
    titleKey: 'nav.net_worth',
    load: () => import('./screens/net-worth/NetWorthScreen.vue'),
  },
  '/payees': {
    titleKey: 'nav.payees',
    load: () => import('./screens/payees/PayeesScreen.vue'),
  },
  '/payment-calendar': {
    titleKey: 'nav.payment_calendar',
    load: () => import('./screens/payment-calendar/PaymentCalendarScreen.vue'),
  },
  '/planned': {
    titleKey: 'planned.title',
    load: () => import('./screens/planned/PlannedScreen.vue'),
  },
  '/reports': {
    titleKey: 'reports_lib.title',
    load: () => import('./screens/reports/ReportsScreen.vue'),
  },
  '/reports/budget-variance': {
    titleKey: 'reports_lib.budget_variance',
    load: () => import('./screens/reports/BudgetVarianceScreen.vue'),
  },
  '/reports/builder': {
    titleKey: 'reports.title',
    load: () => import('./screens/reports/builder/ReportBuilderScreen.vue'),
  },
  '/reports/income-statement': {
    titleKey: 'reports_lib.income_statement',
    load: () => import('./screens/reports/IncomeStatementScreen.vue'),
  },
  '/reports/largest-transactions': {
    titleKey: 'reports_lib.largest_transactions',
    load: () => import('./screens/reports/LargestTransactionsScreen.vue'),
  },
  '/reports/money-flow': {
    titleKey: 'reports_lib.money_flow',
    load: () => import('./screens/reports/MoneyFlowScreen.vue'),
  },
  '/reports/savings-rate': {
    titleKey: 'reports_lib.savings_rate',
    load: () => import('./screens/reports/SavingsRateScreen.vue'),
  },
  '/reports/spending-by-category': {
    titleKey: 'reports_lib.spending_by_category',
    load: () => import('./screens/reports/SpendingByCategoryScreen.vue'),
  },
  '/reports/top-merchants': {
    titleKey: 'reports_lib.top_merchants',
    load: () => import('./screens/reports/TopMerchantsScreen.vue'),
  },
  '/reports/yoy': {
    titleKey: 'reports_lib.yoy',
    load: () => import('./screens/reports/YearOverYearScreen.vue'),
  },
  '/reports/ytd-summary': {
    titleKey: 'reports_lib.ytd_summary',
    load: () => import('./screens/reports/YtdSummaryScreen.vue'),
  },
  '/rules': {
    titleKey: 'nav.rules',
    load: () => import('./screens/rules/RulesScreen.vue'),
  },
  '/settings': {
    titleKey: 'settings.title',
    load: () => import('./screens/settings/SettingsScreen.vue'),
  },
  '/settings/{tab}': {
    titleKey: 'settings.title',
    load: () => import('./screens/settings/SettingsScreen.vue'),
  },
  '/tags': {
    titleKey: 'nav.tags',
    load: () => import('./screens/tags/TagsScreen.vue'),
  },
  '/transactions': {
    titleKey: 'nav.transactions',
    load: () => import('./screens/transactions/TransactionsScreen.vue'),
  },
  '/wizard': {
    titleKey: 'nav.wizard',
    load: () => import('./screens/wizard/hub/WizardScreen.vue'),
  },
  '/wizard/annual-review': {
    titleKey: 'annual_review.title',
    load: () => import('./screens/wizard/annual-review/AnnualReviewScreen.vue'),
  },
  '/wizard/budget-builder': {
    titleKey: 'budget_builder.title',
    load: () => import('./screens/wizard/budget-builder/BudgetBuilderScreen.vue'),
  },
  '/wizard/gifts': {
    titleKey: 'gifts.title',
    load: () => import('./screens/gifts/GiftsScreen.vue'),
  },
  '/wizard/monthly-readiness': {
    titleKey: 'monthly_readiness.title',
    load: () => import('./screens/wizard/monthly-readiness/MonthlyReadinessScreen.vue'),
  },
  '/wizard/pay-yourself': {
    titleKey: 'salary.title',
    load: () => import('./screens/wizard/pay-yourself/PayYourselfScreen.vue'),
  },
  '/wizard/personal-loans': {
    titleKey: 'personal_loans.title',
    load: () => import('./screens/wizard/personal-loans/PersonalLoansScreen.vue'),
  },
  '/wizard/safety-funds': {
    titleKey: 'nav.safety_funds',
    load: () => import('./screens/wizard/safety-funds/FundsScreen.vue'),
  },
  '/wizard/safety-funds/{fund_id}': {
    titleKey: 'nav.safety_funds',
    load: () => import('./screens/wizard/safety-funds/IrregularFundScreen.vue'),
  },
  '/wizard/scenarios': {
    titleKey: 'scenarios.title',
    load: () => import('./screens/wizard/scenarios/ScenariosScreen.vue'),
  },
  '/wizard/subscriptions': {
    titleKey: 'subscriptions.title',
    load: () => import('./screens/wizard/subscriptions/SubscriptionsScreen.vue'),
  },
  '/wizard/unplanned-radar': {
    titleKey: 'unplanned_radar.title',
    load: () => import('./screens/wizard/unplanned-radar/UnplannedRadarScreen.vue'),
  },
};
