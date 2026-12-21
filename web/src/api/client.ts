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

/**
 * For a call whose body is a file: `api.PUT(path, { params, ...sendFile(file) })`. The
 * file goes as it is, not as JSON and not multipart, through the same middleware as
 * every other call. What it really is, the API reads from its bytes.
 */
export function sendFile(file: File) {
  return {
    body: file,
    bodySerializer: (body: unknown) => body as File,
    headers: { 'Content-Type': file.type || 'application/octet-stream' },
  };
}

export function connectApi(host: SessionHost): void {
  api.use(sessionMiddleware(host));
}
