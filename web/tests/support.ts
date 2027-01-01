// SPDX-License-Identifier: AGPL-3.0-or-later
import { vi } from 'vitest';
import type { Session } from '../src/api/session';

/** The answer of `GET /api/v1/session`, with made-up values. */
export function session(changes: Partial<Session> = {}): Session {
  return {
    member_user_id: 1,
    username: 'anna.nowak',
    family_id: 7,
    language: 'pl',
    currency: 'PLN',
    dark_mode: true,
    sidebar_mini: false,
    accounts_group_by: 'type',
    accounts_collapsed: [],
    payee_dedupe_max_distance: 2,
    housekeeping_duplicate_days: 365,
    payment_calendar_overdue_days: 30,
    subscriptions_detector_days: 730,
    transactions_page_size: 50,
    transactions_grouping: 'none',
    transactions_upcoming_days: 7,
    week_start_mode: 'iso_monday',
    default_account_id: null,
    import_skip_duplicates_default: true,
    transfer_pairing_days: 3,
    transfer_amount_tolerance: '0.01',
    budget_month_start_day: 1,
    auto_post_due_on_startup: false,
    payee_automerge_enabled: false,
    payee_automerge_threshold: 0.92,
    demo_banner: false,
    instance_admin: false,
    api_docs: false,
    csrf_token: 'token-1',
    locked: false,
    encryption: false,
    household_max_members: 10,
    ...changes,
  };
}

export function refusal(status: number, code: string, extra: object = {}): Response {
  return Response.json({ error: { code, message: `refused: ${code}`, ...extra } }, { status });
}

export interface SentRequest {
  readonly method: string;
  readonly path: string;
  readonly csrf: string | null;
}

const bodies = new WeakMap<SentRequest, Promise<string>>();

/** What a request sent, as text: an empty one for a call without a body. */
export function bodyOf(request: SentRequest): Promise<string> {
  return bodies.get(request) ?? Promise.resolve('');
}

type Answer = Response | Promise<Response> | Error;

/** Replaces `fetch`. Each path answers from its list, the last answer again and again. */
export function mockFetch(answers: Record<string, Answer | readonly Answer[]>): SentRequest[] {
  const sent: SentRequest[] = [];
  const queues = new Map(Object.entries(answers).map(([key, value]) => [key, [value].flat()]));
  vi.stubGlobal('fetch', (input: Request | string) => {
    const request = new Request(
      new URL(input instanceof Request ? input.url : input, location.href),
      {
        ...(input instanceof Request ? { method: input.method, headers: input.headers } : {}),
      },
    );
    const path = new URL(request.url).pathname;
    const one = { method: request.method, path, csrf: request.headers.get('X-Kaleta-CSRF') };
    sent.push(one);
    if (input instanceof Request) bodies.set(one, input.clone().text());
    const queue = queues.get(path) ?? [];
    const answer = queue.length > 1 ? queue.shift() : queue[0];
    if (answer === undefined) return Promise.reject(new Error(`No answer for ${path}`));
    if (answer instanceof Error) return Promise.reject(answer);
    return Promise.resolve(answer).then((response) => response.clone());
  });
  return sent;
}
