// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * The browser session: who is signed in, the CSRF proof, and what a refusal means.
 *
 * The one place that knows `GET /api/v1/session`. Every read of it counts as
 * activity, so it is read when a page opens and after an old token, never on a
 * timer: that would keep an idle session alive.
 */
import type { Middleware } from 'openapi-fetch';
import type { components } from '../generated/api';

const SESSION_URL = '/api/v1/session';
const CSRF_HEADER = 'X-Kaleta-CSRF';
const SAFE_METHODS: ReadonlySet<string> = new Set(['GET', 'HEAD', 'OPTIONS']);

export type Session = Readonly<components['schemas']['BrowserSessionResponse']>;

/** The API's `{"error": {...}}`, or what stands in for it. */
export interface ApiFailure {
  readonly status: number;
  readonly code: string;
  /** English; `failureText` finds the member's language. */
  readonly message: string;
  readonly messageKey?: string;
  readonly params?: Readonly<Record<string, string>>;
  /** The request field it is about, when it is about one. */
  readonly field?: string;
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

/** The parts only some errors have; a key without a value is left out. */
function details(error: Record<string, unknown>): Partial<ApiFailure> {
  const { event_id: eventId, message_key: messageKey, field, params } = error;
  return {
    ...(typeof eventId === 'string' ? { eventId } : {}),
    ...(typeof messageKey === 'string' ? { messageKey } : {}),
    ...(typeof field === 'string' ? { field } : {}),
    ...(isRecord(params) ? { params: params as Record<string, string> } : {}),
  };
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
    ...details(error),
  };
}

export async function fetchSession(): Promise<Session> {
  const response = await fetch(SESSION_URL, { cache: 'no-store' }).catch(() => null);
  if (response === null) {
    throw new ApiError({ status: 0, code: UNREACHABLE, message: '' });
  }
  if (!response.ok) throw new ApiError(await readFailure(response));
  return (await response.json()) as Session;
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
  // A member's id is only unique within a family, so both have to match.
  if (now.member_user_id !== before.member_user_id || now.family_id !== before.family_id) {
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

/** Answers a call has dealt with itself, so that nothing else reports them. */
const handled = new WeakSet<Response>();

/**
 * For the `middleware` of one call: a refusal with `code` calls `act` instead of
 * being shown. For a refusal that needs an answer, not a message.
 */
export function onRefusal(code: string, act: () => void): Middleware {
  return {
    async onResponse({ response }) {
      if (!response.ok && (await readFailure(response)).code === code) {
        handled.add(response);
        act();
      }
      return undefined;
    },
  };
}

/** Sends the CSRF proof with every write, and acts on every refusal, in one place. */
export function sessionMiddleware(host: SessionHost): Middleware {
  return {
    onRequest({ request }) {
      if (!SAFE_METHODS.has(request.method)) {
        request.headers.set(CSRF_HEADER, host.current().csrf_token);
      }
      return request;
    },
    async onResponse({ response }) {
      if (!response.ok && !handled.has(response)) await settle(await readFailure(response), host);
      return undefined;
    },
    // An answer rather than an exception, so a caller has one kind of failure.
    onError() {
      const error = { code: UNREACHABLE, message: '' };
      return Response.json({ error }, { status: 503 });
    },
  };
}
