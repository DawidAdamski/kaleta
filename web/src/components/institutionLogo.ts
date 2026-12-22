// SPDX-License-Identifier: AGPL-3.0-or-later
import type { components } from '../generated/api';

/**
 * Where an institution's logo is. Only for the `src` of an `<img>`: a logo may be an
 * SVG, which must never become part of the page. The browser keeps the answer for five
 * minutes, so the time of the last change is in the address and a new logo is seen at once.
 */
export function logoUrl({
  id,
  updated_at,
}: Pick<components['schemas']['InstitutionResponse'], 'id' | 'updated_at'>): string {
  return `/api/v1/institutions/${id}/logo?v=${encodeURIComponent(updated_at)}`;
}
