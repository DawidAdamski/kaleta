// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The routines the wizard leads to, in the order of the old index: by topic, each with
 * the page it opens. Every one of them has a page now, so the old "Not built" row and
 * its footnote are gone. A constant of the page, as the inventory allows: it decides
 * nothing about money or dates.
 */
import type { MessageKey } from '../../../i18n';

export type RoutineKey =
  | 'next_month'
  | 'unplanned'
  | 'sub_tracker'
  | 'sub_renewals'
  | 'sub_audit'
  | 'sub_cost_trends'
  | 'emergency'
  | 'irregular'
  | 'vacation'
  | 'salary'
  | 'budget_builder'
  | 'scenarios'
  | 'annual_review'
  | 'personal_loans';

export interface Routine {
  readonly key: RoutineKey;
  readonly icon: string;
  readonly section: MessageKey;
  readonly path: string;
}

const SUBSCRIPTIONS = '/wizard/subscriptions';
const FUNDS = '/wizard/safety-funds';

export const ROUTINES: readonly Routine[] = [
  {
    key: 'next_month',
    icon: 'event_available',
    section: 'wizard.section_monthly',
    path: '/wizard/monthly-readiness',
  },
  {
    key: 'unplanned',
    icon: 'search',
    section: 'wizard.section_monthly',
    path: '/wizard/unplanned-radar',
  },
  {
    key: 'sub_tracker',
    icon: 'autorenew',
    section: 'wizard.section_subscriptions',
    path: SUBSCRIPTIONS,
  },
  {
    key: 'sub_renewals',
    icon: 'notifications_active',
    section: 'wizard.section_subscriptions',
    path: SUBSCRIPTIONS,
  },
  {
    key: 'sub_audit',
    icon: 'cancel',
    section: 'wizard.section_subscriptions',
    path: SUBSCRIPTIONS,
  },
  {
    key: 'sub_cost_trends',
    icon: 'trending_up',
    section: 'wizard.section_subscriptions',
    path: SUBSCRIPTIONS,
  },
  { key: 'emergency', icon: 'local_fire_department', section: 'wizard.section_funds', path: FUNDS },
  { key: 'irregular', icon: 'build_circle', section: 'wizard.section_funds', path: FUNDS },
  { key: 'vacation', icon: 'beach_access', section: 'wizard.section_funds', path: FUNDS },
  {
    key: 'salary',
    icon: 'payments',
    section: 'wizard.section_income',
    path: '/wizard/pay-yourself',
  },
  {
    key: 'budget_builder',
    icon: 'checklist',
    section: 'wizard.section_budget',
    path: '/wizard/budget-builder',
  },
  {
    key: 'scenarios',
    icon: 'science',
    section: 'wizard.section_budget',
    path: '/wizard/scenarios',
  },
  {
    key: 'annual_review',
    icon: 'event_repeat',
    section: 'wizard.section_budget',
    path: '/wizard/annual-review',
  },
  {
    key: 'personal_loans',
    icon: 'handshake',
    section: 'wizard.section_loans',
    path: '/wizard/personal-loans',
  },
];

export function routineTitle(key: RoutineKey): MessageKey {
  return `wizard.step_${key}`;
}

/** The one line the row shows: `3d` reads the index at a glance. */
export function routineShort(key: RoutineKey): MessageKey {
  return `wizard.step_${key}_short`;
}

/** The whole description, for the row's tooltip. */
export function routineText(key: RoutineKey): MessageKey {
  return `wizard.step_${key}_desc`;
}
