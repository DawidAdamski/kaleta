# SPDX-License-Identifier: AGPL-3.0-or-later
from kaleta.services import attribution as _attribution  # noqa: F401 — registers the flush hook
from kaleta.services.account_service import AccountService
from kaleta.services.annual_review_service import AnnualReviewService
from kaleta.services.api_token_service import ApiTokenService
from kaleta.services.asset_service import AssetService
from kaleta.services.audit_service import AuditService
from kaleta.services.auth_service import AuthService
from kaleta.services.backup_service import BackupService
from kaleta.services.budget_service import BudgetService, RealizationTotals
from kaleta.services.bug_report_service import BugReportService
from kaleta.services.category_service import CategoryService
from kaleta.services.category_template_service import CategoryTemplateService
from kaleta.services.credit_service import CreditService
from kaleta.services.currency_rate_service import CurrencyRateService
from kaleta.services.day_totals import DayTotals
from kaleta.services.dedupe_service import DedupeService
from kaleta.services.gift_service import GiftService
from kaleta.services.hosted_mfa_service import FactorGateway, HostedEnrolment, HostedMfaService
from kaleta.services.import_rule_service import ImportRuleService
from kaleta.services.institution_service import InstitutionService
from kaleta.services.investment_service import InvestmentService
from kaleta.services.irregular_item_service import IrregularItemService
from kaleta.services.ledger_service import LedgerFilters, LedgerPage, LedgerService
from kaleta.services.member_name_service import MemberNameService
from kaleta.services.mfa_service import MfaEnrolment, MfaService, MfaStatus
from kaleta.services.money_flow_service import MoneyFlowService
from kaleta.services.monthly_readiness_service import MonthlyReadinessService
from kaleta.services.nbp_rate_service import NbpRateService
from kaleta.services.net_worth_service import NetWorthService
from kaleta.services.notification_service import NotificationService
from kaleta.services.payee_service import PayeeService
from kaleta.services.personal_loan_service import PersonalLoanService
from kaleta.services.planned_price_drift_service import PlannedPriceDriftService
from kaleta.services.planned_transaction_service import PlannedTransactionService
from kaleta.services.report_service import ReportService
from kaleta.services.reserve_fund_service import ReserveFundService
from kaleta.services.rule_service import RuleService
from kaleta.services.salary_service import SalaryService
from kaleta.services.saved_report_service import SavedReportService
from kaleta.services.scenario_service import ScenarioService
from kaleta.services.session import with_public_session, with_session
from kaleta.services.subscription_service import SubscriptionService
from kaleta.services.tag_service import TagService
from kaleta.services.tenant_service import TenantService
from kaleta.services.transaction_service import TransactionService
from kaleta.services.unplanned_radar_service import UnplannedRadarService
from kaleta.services.wizard_action_service import WizardActionService
from kaleta.services.wizard_projection_service import WizardProjectionService
from kaleta.services.yearly_plan_service import YearlyPlanService

__all__ = [
    "AccountService",
    "AnnualReviewService",
    "ApiTokenService",
    "AssetService",
    "AuditService",
    "AuthService",
    "BackupService",
    "BudgetService",
    "BugReportService",
    "CategoryService",
    "CategoryTemplateService",
    "CreditService",
    "CurrencyRateService",
    # Reductions over what the services above return, not services of their
    # own: no session, nothing to construct.
    "DayTotals",
    "DedupeService",
    "FactorGateway",
    "GiftService",
    "HostedEnrolment",
    "HostedMfaService",
    "ImportRuleService",
    "InstitutionService",
    "InvestmentService",
    "IrregularItemService",
    "LedgerFilters",
    "LedgerPage",
    "LedgerService",
    "MemberNameService",
    "MfaEnrolment",
    "MfaService",
    "MfaStatus",
    "MoneyFlowService",
    "MonthlyReadinessService",
    "NbpRateService",
    "NetWorthService",
    "NotificationService",
    "PayeeService",
    "PersonalLoanService",
    "PlannedPriceDriftService",
    "PlannedTransactionService",
    "RealizationTotals",
    "ReportService",
    "ReserveFundService",
    "RuleService",
    "SalaryService",
    "SavedReportService",
    "ScenarioService",
    "SubscriptionService",
    "TagService",
    "TenantService",
    "TransactionService",
    "UnplannedRadarService",
    "WizardActionService",
    "WizardProjectionService",
    "YearlyPlanService",
    "with_public_session",
    "with_session",
]
