// SPDX-License-Identifier: AGPL-3.0-or-later
/** How an irregular fund's page writes what the API gives it. Nothing is computed. */
import type { components } from '../../../generated/api';
import { t, translated, type MessageKey } from '../../../i18n';
import { figuresText } from '../../../money';

type Schemas = components['schemas'];
type Group = Schemas['IrregularFundGroup'];

const MONTHS = [
  'payment_calendar.month_1',
  'payment_calendar.month_2',
  'payment_calendar.month_3',
  'payment_calendar.month_4',
  'payment_calendar.month_5',
  'payment_calendar.month_6',
  'payment_calendar.month_7',
  'payment_calendar.month_8',
  'payment_calendar.month_9',
  'payment_calendar.month_10',
  'payment_calendar.month_11',
  'payment_calendar.month_12',
] as const satisfies readonly MessageKey[];

/** A month's name, 1 to 12; "Anytime" for none. */
export function monthText(month: number | null | undefined): string {
  if (month === null || month === undefined) return t('irregular_fund.anytime');
  return t(MONTHS[month - 1] ?? 'irregular_fund.anytime');
}

/** The months to pick from, January first. */
export function monthOptions(): { value: number; label: string }[] {
  return MONTHS.map((key, index) => ({ value: index + 1, label: t(key) }));
}

/** A text the API names by its key, or `fallback` when this build lacks the key. */
export function keyText(
  key: string | null | undefined,
  fallback: string,
  params: Readonly<Record<string, string | number>> = {},
): string {
  return (key ? translated(key, params) : undefined) ?? fallback;
}

/** A group's name: its root category, or what its key says. */
export function groupLabel(group: Group): string {
  return group.label ?? keyText(group.label_key, group.derived_sources[0] ?? group.key);
}

/** "2 items · 2,400.00 a year · 240.00 a month · next: December". */
export function groupSummary(group: Group): string {
  const count = t('irregular_fund.group_count', {
    count: group.item_ids.length + group.derived_sources.length,
  });
  const figures = {
    count,
    yearly: figuresText(group.yearly_total),
    monthly: figuresText(group.monthly_total),
  };
  return group.next_due_month == null
    ? t('irregular_fund.group_summary_no_month', figures)
    : t('irregular_fund.group_summary', { ...figures, month: monthText(group.next_due_month) });
}

/** What the history calls a movement that is no payment. */
export const ENTRY_KINDS = {
  contribution: 'irregular_fund.kind_contribution',
  withdrawal: 'irregular_fund.kind_withdrawal',
  unplanned: 'irregular_fund.kind_unplanned',
  payment: 'irregular_fund.paid_for',
} as const satisfies Readonly<Record<Schemas['IrregularEntryKind'], MessageKey>>;

/** 0 in the "paid for" choice: no item, an unplanned cost. */
export const UNPLANNED = 0;

export function paidForOptions(
  items: readonly Schemas['IrregularItemResponse'][],
): { value: number; label: string }[] {
  return [
    { value: UNPLANNED, label: t('irregular_fund.unplanned_option') },
    ...items.map((item) => ({ value: item.id, label: item.name })),
  ];
}
