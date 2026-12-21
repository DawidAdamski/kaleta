// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The typed client for `/api/v1`, generated from the app's OpenAPI document.
 *
 * A call never throws for a refusal: it resolves with `error` set, and the
 * session middleware has already told the member or left the page.
 */
import createClient from 'openapi-fetch';
import type { paths } from '../generated/api';
import { sessionMiddleware, type SessionHost } from './session';

export const api = createClient<paths>({
  baseUrl: window.location.origin,
  // Looked up at each call, so that a test can replace it.
  fetch: (request) => globalThis.fetch(request),
});

export function connectApi(host: SessionHost): void {
  api.use(sessionMiddleware(host));
}
