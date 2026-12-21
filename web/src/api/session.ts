// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The browser session: who is signed in, the CSRF proof, and what a refusal means.
 *
 * Everything the SPA knows about `GET /api/v1/session` is in this file. The
 * endpoint is built by plan spa-session-writes; once it is in the OpenAPI
 * document, `SessionWire` becomes the generated type and nothing else changes.
 */
import type { Middleware } from 'openapi-fetch';

const SESSION_URL = '/api/v1/session';
const CSRF_HEADER = 'X-Kaleta-CSRF';
const SAFE_METHODS: ReadonlySet<string> = new Set(['GET', 'HEAD', 'OPTIONS']);

interface SessionWire {
  member_id: number;
  user_name: string;
  family_id: number;
  language: string;
  dark_mode: boolean;
  sidebar_mini: boolean;
  csrf_token: string;
  locked: boolean;
}

export interface Session {
  readonly memberId: number;
  readonly userName: string;
  readonly familyId: number;
  readonly language: string;
  readonly darkMode: boolean;
  readonly sidebarMini: boolean;
  readonly csrfToken: string;
  readonly locked: boolean;
}

/** The API's `{"error": {...}}`, or what stands in for it. */
export interface ApiFailure {
  readonly status: number;
  readonly code: string;
  readonly message: string;
  readonly eventId?: string;
}

export class ApiError extends Error {
  constructor(readonly failure: ApiFailure) {
    super(failure.message);
  }
}

/** The code of a request that got no answer at all. */
export const UNREACHABLE = 'unreachable';

/** What this module needs from the page around it. */
export interface SessionHost {
  current(): Session;
  replace(next: Session): void;
  report(failure: ApiFailure): void;
  path(): string;
  leave(url: string): void;
  reload(): void;
}

export function signInUrl(path: string): string {
  return `/login?redirect_to=${encodeURIComponent(path)}`;
}

export function unlockUrl(path: string): string {
  return `/unlock?redirect_to=${encodeURIComponent(path)}`;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null;
}

function text(value: unknown, otherwise: string): string {
  return typeof value === 'string' ? value : otherwise;
}

async function readFailure(response: Response): Promise<ApiFailure> {
  // A copy: the caller still gets to read the body.
  const body: unknown = await response
    .clone()
    .json()
    .catch(() => null);
  const error = isRecord(body) && isRecord(body.error) ? body.error : {};
  return {
    status: response.status,
    code: text(error.code, 'error'),
    message: text(error.message, `HTTP ${response.status}`),
    ...(typeof error.event_id === 'string' ? { eventId: error.event_id } : {}),
  };
}

export async function fetchSession(): Promise<Session> {
  const response = await fetch(SESSION_URL, { cache: 'no-store' }).catch(() => null);
  if (response === null) {
    throw new ApiError({ status: 0, code: UNREACHABLE, message: '' });
  }
  if (!response.ok) throw new ApiError(await readFailure(response));
  const wire = (await response.json()) as SessionWire;
  return {
    memberId: wire.member_id,
    userName: wire.user_name,
    familyId: wire.family_id,
    language: wire.language,
    darkMode: wire.dark_mode,
    sidebarMini: wire.sidebar_mini,
    csrfToken: wire.csrf_token,
    locked: wire.locked,
  };
}

/**
 * The write was refused because its token is old. It is never sent again: this
 * tab may have been left open across another sign-in, and its form must not be
 * saved into somebody else's family.
 */
async function renewToken(refused: ApiFailure, host: SessionHost): Promise<void> {
  const before = host.current();
  let now: Session;
  try {
    now = await fetchSession();
  } catch (error) {
    if (!(error instanceof ApiError)) throw error;
    await settle(error.failure, host);
    return;
  }
  if (now.memberId !== before.memberId || now.familyId !== before.familyId) {
    host.reload();
    return;
  }
  host.replace(now);
  host.report(refused);
}

async function settle(failure: ApiFailure, host: SessionHost): Promise<void> {
  if (failure.status === 401) host.leave(signInUrl(host.path()));
  else if (failure.status === 423) host.leave(unlockUrl(host.path()));
  else if (failure.status === 403 && failure.code === 'csrf_failed')
    await renewToken(failure, host);
  else host.report(failure);
}

/** Sends the CSRF proof with every write, and acts on every refusal, in one place. */
export function sessionMiddleware(host: SessionHost): Middleware {
  return {
    onRequest({ request }) {
      if (!SAFE_METHODS.has(request.method)) {
        request.headers.set(CSRF_HEADER, host.current().csrfToken);
      }
      return request;
    },
    async onResponse({ response }) {
      if (!response.ok) await settle(await readFailure(response), host);
      return undefined;
    },
    // An answer rather than an exception, so a caller has one kind of failure.
    onError() {
      const error = { code: UNREACHABLE, message: '' };
      return Response.json({ error }, { status: 503 });
    },
  };
}
