// SPDX-License-Identifier: AGPL-3.0-or-later
/** The plan as the page edits it, and as it goes back to the API. */
import type { components } from '../../../generated/api';

type Payload = components['schemas']['YearlyPlanPayload'];
export type Request = components['schemas']['YearlyPlanRequest'];

/** The three sections the page edits; the reserve lines go back as they came. */
export const SECTIONS = ['income', 'fixed', 'variable'] as const;
export type Section = (typeof SECTIONS)[number];

/** A line being edited. `key` tells Vue which line is which while lines come and go. */
export interface Line {
  readonly key: number;
  name: string;
  amount: string;
  category_id: number | null;
}

export interface EditedPlan {
  readonly year: number;
  readonly lines: Record<Section, Line[]>;
  readonly reserves: Payload['reserves_lines'];
}

let lastKey = 0;

export function newLine(name: string, category_id: number | null = null): Line {
  lastKey += 1;
  return { key: lastKey, name, amount: '0.00', category_id };
}

export function edited(plan: Payload): EditedPlan {
  const line = (name: string, amount: string, category_id: number | null = null) => ({
    ...newLine(name, category_id),
    amount,
  });
  return {
    year: plan.year,
    lines: {
      income: (plan.income_lines ?? []).map((x) => line(x.name, x.amount)),
      fixed: (plan.fixed_lines ?? []).map((x) => line(x.name, x.amount, x.category_id ?? null)),
      variable: (plan.variable_lines ?? []).map((x) => line(x.name, x.amount, x.category_id)),
    },
    reserves: plan.reserves_lines ?? [],
  };
}

/** Where the API names a line's refusals: `variable_lines.2`. */
export function lineField(section: Section, index: number): string {
  return `${section}_lines.${index}`;
}

/** Every field of every line, for the refusals the page shows at a line. */
export function fieldNames(plan: EditedPlan): string[] {
  return SECTIONS.flatMap((section) =>
    plan.lines[section].flatMap((_line, index) =>
      ['name', 'amount', 'category_id'].map((part) => `${lineField(section, index)}.${part}`),
    ),
  );
}

export function request(plan: EditedPlan): Request {
  const { income, fixed, variable } = plan.lines;
  return {
    year: plan.year,
    income_lines: income.map(({ name, amount }) => ({ name, amount })),
    fixed_lines: fixed.map(({ name, amount, category_id }) => ({ name, amount, category_id })),
    // A line without its category is the API's to refuse, at the line.
    variable_lines: variable.map(({ name, amount, category_id }) => ({
      name,
      amount,
      category_id,
    })),
    reserves_lines: plan.reserves.map(({ name, amount }) => ({ name, amount })),
  };
}
