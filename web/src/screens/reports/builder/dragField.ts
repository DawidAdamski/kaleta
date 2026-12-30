// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * A field dragged from the rail into the sentence. Its group travels as the type
 * of the data, which a part of the sentence can read while the field is over it
 * (the value itself is only readable on the drop): a grouping is not a measure.
 */
export type DragGroup = 'dimension' | 'metric';

export const FIELD_TYPE: Readonly<Record<DragGroup, string>> = {
  dimension: 'application/x-kaleta-dimension',
  metric: 'application/x-kaleta-metric',
};

/** The body's class while a field is in the air: the parts that take it light up. */
export const DRAGGING = 'k-dragging';

export function writeField(transfer: DataTransfer, group: DragGroup, key: string): void {
  transfer.setData(FIELD_TYPE[group], key);
  // Some browsers start no drag without a plain text.
  transfer.setData('text/plain', key);
  transfer.effectAllowed = 'copy';
}

/** The field dropped, when it is of `group`. */
export function readField(transfer: DataTransfer, group: DragGroup): string | undefined {
  return transfer.getData(FIELD_TYPE[group]) || undefined;
}
