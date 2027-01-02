// SPDX-License-Identifier: AGPL-3.0-or-later
/** How the Household panel writes a moment: in the browser's own time zone. */

function pad(value: number): string {
  return String(value).padStart(2, '0');
}

/** `2027-01-05`, or `—` when there is none. */
export function dayText(iso: string | null): string {
  if (iso === null) return '—';
  const moment = new Date(iso);
  return `${moment.getFullYear()}-${pad(moment.getMonth() + 1)}-${pad(moment.getDate())}`;
}

/** `2027-01-05 14:30`: when an invitation link stops working. */
export function momentText(iso: string): string {
  const moment = new Date(iso);
  return `${dayText(iso)} ${pad(moment.getHours())}:${pad(moment.getMinutes())}`;
}
