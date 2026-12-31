// SPDX-License-Identifier: AGPL-3.0-or-later
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';

type Entry = components['schemas']['AuditEntryResponse'];

/** Fields of a change listed by name before the rest is a count. */
const NAMED_FIELDS = 6;

const OPERATIONS = {
  INSERT: { key: 'audit.op_insert', color: 'positive' },
  UPDATE: { key: 'audit.op_update', color: 'warning' },
  DELETE: { key: 'audit.op_delete', color: 'negative' },
  AUTH: { key: 'audit.op_auth', color: 'grey' },
} as const;

/** The badge of an operation; one the page does not know shows as it is. */
export function operationBadge(operation: string): { label: string; color: string } {
  const known = OPERATIONS[operation as keyof typeof OPERATIONS] as
    (typeof OPERATIONS)[keyof typeof OPERATIONS] | undefined;
  return known === undefined
    ? { label: operation, color: 'grey' }
    : { label: t(known.key), color: known.color };
}

/** Only changes to the data can be reverted, not sign-ins and tokens. */
export function revertible(entry: Entry): boolean {
  return !entry.reverted && entry.operation in OPERATIONS && entry.operation !== 'AUTH';
}

/** What a change touched: the fields of an update, or that a whole record came or went. */
export function changesSummary(entry: Entry): string {
  if (entry.operation === 'UPDATE') {
    const fields = entry.changed_fields;
    if (fields.length === 0) return '—';
    const named = fields.slice(0, NAMED_FIELDS).join(', ');
    return fields.length > NAMED_FIELDS ? `${named} +${fields.length - NAMED_FIELDS}` : named;
  }
  if (entry.operation === 'INSERT') return t('audit.new_record');
  if (entry.operation === 'DELETE') return t('audit.record_deleted');
  return '—';
}

/** `2026-10-01 14:05:09` in the browser's time zone. */
export function timestampText(iso: string): string {
  const at = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, '0');
  return (
    `${at.getFullYear()}-${pad(at.getMonth() + 1)}-${pad(at.getDate())} ` +
    `${pad(at.getHours())}:${pad(at.getMinutes())}:${pad(at.getSeconds())}`
  );
}
