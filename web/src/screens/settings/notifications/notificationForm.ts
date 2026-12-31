// SPDX-License-Identifier: AGPL-3.0-or-later
/** What the two notification forms share. */

/**
 * A number field's value for the API. An empty field is `NaN`, which JSON sends
 * as `null`, so the API refuses it at its field instead of saving a zero.
 */
export function wholeNumber(value: number | string): number {
  return typeof value === 'number' ? value : Number.NaN;
}

/** `22:00:00` from the API as a time field shows it: `22:00`; none is empty. */
export function timeText(value: string | null | undefined): string {
  return value ? value.slice(0, 5) : '';
}

/** A time field's value for the API: empty is none. */
export function timeValue(text: string): string | null {
  return text === '' ? null : text;
}
