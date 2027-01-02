# SPDX-License-Identifier: AGPL-3.0-or-later
from fastapi import APIRouter, Depends

from kaleta.api.deps import require_api_auth
from kaleta.api.v1.account import router as account_router
from kaleta.api.v1.accounts import router as accounts_router
from kaleta.api.v1.annual_review import router as annual_review_router
from kaleta.api.v1.assets import router as assets_router
from kaleta.api.v1.audit import router as audit_router
from kaleta.api.v1.auth import router as auth_router
from kaleta.api.v1.backup import router as backup_router
from kaleta.api.v1.budgets import router as budgets_router
from kaleta.api.v1.bug_reports import router as bug_reports_router
from kaleta.api.v1.categories import router as categories_router
from kaleta.api.v1.categorisation_rules import router as categorisation_rules_router
from kaleta.api.v1.category_templates import router as category_templates_router
from kaleta.api.v1.credit import router as credit_router
from kaleta.api.v1.currency_rates import router as currency_rates_router
from kaleta.api.v1.dashboard import router as dashboard_router
from kaleta.api.v1.dashboard_activity import router as dashboard_activity_router
from kaleta.api.v1.dashboard_money import router as dashboard_money_router
from kaleta.api.v1.data import router as data_router
from kaleta.api.v1.forecast import router as forecast_router
from kaleta.api.v1.gifts import router as gifts_router
from kaleta.api.v1.holdings import router as holdings_router
from kaleta.api.v1.household import router as household_router
from kaleta.api.v1.housekeeping import router as housekeeping_router
from kaleta.api.v1.import_rules import router as import_rules_router
from kaleta.api.v1.imports import router as imports_router
from kaleta.api.v1.instance import router as instance_router
from kaleta.api.v1.institutions import router as institutions_router
from kaleta.api.v1.ledger import router as ledger_router
from kaleta.api.v1.monthly_readiness import router as monthly_readiness_router
from kaleta.api.v1.net_worth import router as net_worth_router
from kaleta.api.v1.notifications import router as notifications_router
from kaleta.api.v1.payees import router as payees_router
from kaleta.api.v1.payment_calendar import router as payment_calendar_router
from kaleta.api.v1.personal_loans import router as personal_loans_router
from kaleta.api.v1.planned import router as planned_router
from kaleta.api.v1.report_builder import router as report_builder_router
from kaleta.api.v1.reports import router as reports_router
from kaleta.api.v1.reserve_funds import router as reserve_funds_router
from kaleta.api.v1.salary import router as salary_router
from kaleta.api.v1.subscriptions import router as subscriptions_router
from kaleta.api.v1.tags import router as tags_router
from kaleta.api.v1.tokens import router as tokens_router
from kaleta.api.v1.transactions import router as transactions_router
from kaleta.api.v1.transfer_pairs import router as transfer_pairs_router
from kaleta.api.v1.two_factor import router as two_factor_router
from kaleta.api.v1.unplanned_radar import router as unplanned_radar_router
from kaleta.api.v1.wizard_hub import router as wizard_hub_router
from kaleta.api.v1.yearly_plans import router as yearly_plans_router

v1_router = APIRouter(prefix="/v1", dependencies=[Depends(require_api_auth)])
v1_router.include_router(accounts_router)
v1_router.include_router(auth_router)
v1_router.include_router(two_factor_router)
v1_router.include_router(tokens_router)
v1_router.include_router(institutions_router)
v1_router.include_router(categories_router)
v1_router.include_router(category_templates_router)
v1_router.include_router(import_rules_router)
v1_router.include_router(audit_router)
v1_router.include_router(categorisation_rules_router)
v1_router.include_router(tags_router)
v1_router.include_router(imports_router)
v1_router.include_router(transactions_router)
v1_router.include_router(ledger_router)
v1_router.include_router(transfer_pairs_router)
v1_router.include_router(budgets_router)
v1_router.include_router(yearly_plans_router)
v1_router.include_router(payees_router)
v1_router.include_router(housekeeping_router)
v1_router.include_router(subscriptions_router)
v1_router.include_router(planned_router)
v1_router.include_router(payment_calendar_router)
v1_router.include_router(personal_loans_router)
v1_router.include_router(reserve_funds_router)
v1_router.include_router(gifts_router)
v1_router.include_router(net_worth_router)
v1_router.include_router(holdings_router)
v1_router.include_router(credit_router)
v1_router.include_router(assets_router)
v1_router.include_router(notifications_router)
v1_router.include_router(currency_rates_router)
v1_router.include_router(backup_router)
v1_router.include_router(data_router)
v1_router.include_router(reports_router)
v1_router.include_router(report_builder_router)
v1_router.include_router(forecast_router)
v1_router.include_router(monthly_readiness_router)
v1_router.include_router(salary_router)
v1_router.include_router(wizard_hub_router)
v1_router.include_router(unplanned_radar_router)
v1_router.include_router(annual_review_router)
v1_router.include_router(dashboard_activity_router)
v1_router.include_router(dashboard_money_router)
v1_router.include_router(dashboard_router)
v1_router.include_router(instance_router)
v1_router.include_router(bug_reports_router)
v1_router.include_router(household_router)
v1_router.include_router(account_router)
