// SPDX-License-Identifier: AGPL-3.0-or-later
/** Leaving the page. In a module of its own, so that tests can watch it. */

/** An ordinary page load, which is how the two halves of the UI meet (ADR-42). */
export function leave(url: string): void {
  window.location.assign(url);
}

export function reload(): void {
  window.location.reload();
}

/** The path the member is on, with its query. */
export function currentPath(): string {
  return window.location.pathname + window.location.search;
}
