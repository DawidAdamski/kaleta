// SPDX-License-Identifier: AGPL-3.0-or-later
/** The roles a saved mapping gives columns, in the order the Import page asks for them. */
const ROLES = ['date', 'amount', 'description', 'payee', 'debit', 'credit'] as const;

/** `date:0, amount:3`: which column each role reads; a dash for a mapping without roles. */
export function columnSummary(mapping: Readonly<Record<string, unknown>>): string {
  const parts = ROLES.flatMap((role) => {
    const column = mapping[role];
    return column === null || column === undefined || column === ''
      ? []
      : [`${role}:${String(column)}`];
  });
  return parts.length > 0 ? parts.join(', ') : '—';
}
