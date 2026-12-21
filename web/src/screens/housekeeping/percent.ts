// SPDX-License-Identifier: AGPL-3.0-or-later

/** A score from 0 to 1 as "96%". */
export function percent(score: number): string {
  return `${Math.round(score * 100)}%`;
}
