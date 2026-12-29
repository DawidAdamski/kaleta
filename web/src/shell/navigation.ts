// SPDX-License-Identifier: AGPL-3.0-or-later
import { useRouter } from 'vue-router';
import { leave } from '../browser';
import { navExact, navGroups, navPinned } from '../generated/shared';
import type { MessageKey } from '../i18n';
import { isPorted } from '../router';

export interface Destination {
  readonly icon: string;
  readonly path: string;
  readonly labelKey: MessageKey;
}

/** Every place the app can go to, in the order of the drawer. */
export const destinations: readonly Destination[] = [
  ...navPinned,
  ...navGroups.flatMap((group): readonly Destination[] => group.items),
];

const EXACT: ReadonlySet<string> = new Set(navExact);

/** Is `current` "at" `path`? The rule of `nav_active` in views/layout.py. */
export function isActive(path: string, current: string): boolean {
  if (current === path) return true;
  return !EXACT.has(path) && current.startsWith(`${path}/`);
}

/** Opens a path of this app, its `#part` kept: in place when it is ported, as a page load when not. */
export function useOpenPage(): (path: string) => Promise<void> {
  const router = useRouter();
  return async (path) => {
    const url = new URL(path, window.location.origin);
    if (url.origin !== window.location.origin) throw new Error(`Not a page of this app: ${path}`);
    const target = url.pathname + url.search + url.hash;
    if (isPorted(router, target)) await router.push(target);
    else leave(target);
  };
}
