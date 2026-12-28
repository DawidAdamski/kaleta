// SPDX-License-Identifier: AGPL-3.0-or-later
import { useRouter } from 'vue-router';
import { isPorted } from '../../../router';

/**
 * The props of a `q-btn` that goes to another page: a ported one opens in the app, any
 * other one as a page of its own. A button inside a link would be two controls in one.
 */
export function useLinkTo(): (path: string) => { to: string } | { href: string } {
  const router = useRouter();
  return (path) => (isPorted(router, path) ? { to: path } : { href: path });
}
