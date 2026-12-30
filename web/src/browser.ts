// SPDX-License-Identifier: AGPL-3.0-or-later
/** Leaving the page. In a module of its own, so that tests can watch it. */

/** Set while the member signs out: the sign-out says where the page goes. */
let signingOut = false;

/**
 * An ordinary page load, which is how the two halves of the UI meet (ADR-42).
 *
 * While a sign-out runs, only `/login` is followed: a page whose requests are
 * refused on the way out (a dashboard's widgets) would otherwise send the member
 * to `/login?redirect_to=…` instead.
 */
export function leave(url: string): void {
  if (signingOut && url !== '/login') return;
  window.location.assign(url);
}

/** A sign-out starts (`true`), or failed and the page stays (`false`). */
export function holdForSignOut(on: boolean): void {
  signingOut = on;
}

export function reload(): void {
  window.location.reload();
}

/** The path the member is on, with its query. */
export function currentPath(): string {
  return window.location.pathname + window.location.search;
}
