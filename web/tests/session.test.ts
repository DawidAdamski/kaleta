// SPDX-License-Identifier: AGPL-3.0-or-later
import createClient from 'openapi-fetch';
import { expect, test, vi } from 'vitest';
import {
  fetchSession,
  sessionMiddleware,
  type ApiFailure,
  type Session,
  type SessionHost,
} from '../src/api/session';
import type { paths } from '../src/generated/api';
import { mockFetch, refusal, sessionWire } from './support';

const SESSION = '/api/v1/session';
const READ = '/api/v1/notifications/3/read';
const DONE = new Response(null, { status: 204 });

const mine: Session = {
  memberId: 1,
  userName: 'anna.nowak',
  familyId: 7,
  language: 'pl',
  darkMode: true,
  sidebarMini: false,
  csrfToken: 'token-1',
  locked: false,
};

function setup() {
  let session = mine;
  const reported: ApiFailure[] = [];
  const host = {
    current: () => session,
    replace: vi.fn((next: Session) => {
      session = next;
    }),
    report: (failure: ApiFailure) => reported.push(failure),
    path: () => '/tags?sort=name',
    leave: vi.fn(),
    reload: vi.fn(),
  } satisfies SessionHost;
  const api = createClient<paths>({
    baseUrl: location.origin,
    fetch: (request) => globalThis.fetch(request),
  });
  api.use(sessionMiddleware(host));
  const write = () =>
    api.POST('/api/v1/notifications/{notification_id}/read', {
      params: { path: { notification_id: 3 } },
    });
  return { api, host, reported, write };
}

test('the session is read into the names the app uses', async () => {
  mockFetch({ [SESSION]: Response.json(sessionWire()) });
  expect(await fetchSession()).toEqual(mine);
});

test('a write carries the CSRF token and a read does not', async () => {
  const sent = mockFetch({ [READ]: DONE, '/api/v1/health': Response.json({}) });
  const { api, write, reported } = setup();
  await write();
  await api.GET('/api/v1/health');
  expect(sent).toEqual([
    { method: 'POST', path: READ, csrf: 'token-1' },
    { method: 'GET', path: '/api/v1/health', csrf: null },
  ]);
  expect(reported).toEqual([]);
});

test('401 goes to the login page and comes back to this path', async () => {
  mockFetch({ [READ]: refusal(401, 'unauthorized') });
  const { host, reported, write } = setup();
  await write();
  expect(host.leave).toHaveBeenCalledExactlyOnceWith('/login?redirect_to=%2Ftags%3Fsort%3Dname');
  expect(reported).toEqual([]);
});

test('423 goes to the unlock page and comes back to this path', async () => {
  mockFetch({ [READ]: refusal(423, 'tenant_locked') });
  const { host, write } = setup();
  await write();
  expect(host.leave).toHaveBeenCalledExactlyOnceWith('/unlock?redirect_to=%2Ftags%3Fsort%3Dname');
});

test('an old token is renewed, the member is told, and the write is not repeated', async () => {
  const sent = mockFetch({
    [READ]: refusal(403, 'csrf_failed'),
    [SESSION]: Response.json(sessionWire({ csrf_token: 'token-2' })),
  });
  const { host, reported, write } = setup();
  const { error } = await write();
  expect(error).toBeDefined();
  expect(sent.map((request) => request.path)).toEqual([READ, SESSION]);
  expect(host.current().csrfToken).toBe('token-2');
  expect(reported.map((failure) => failure.code)).toEqual(['csrf_failed']);
  expect(host.reload).not.toHaveBeenCalled();
});

test.each([{ member_id: 2 }, { family_id: 8 }])(
  'the page reloads when somebody else is signed in now: %o',
  async (change) => {
    const sent = mockFetch({
      [READ]: refusal(403, 'csrf_failed'),
      [SESSION]: Response.json(sessionWire(change)),
    });
    const { host, write } = setup();
    await write();
    expect(host.reload).toHaveBeenCalledOnce();
    expect(host.replace).not.toHaveBeenCalled();
    expect(sent.filter((request) => request.path === READ)).toHaveLength(1);
  },
);

test('a session that ended meanwhile goes to the login page', async () => {
  mockFetch({
    [READ]: refusal(403, 'csrf_failed'),
    [SESSION]: refusal(401, 'unauthorized'),
  });
  const { host, write } = setup();
  await write();
  expect(host.leave).toHaveBeenCalledExactlyOnceWith('/login?redirect_to=%2Ftags%3Fsort%3Dname');
});

test('any other refusal is reported, with its event id', async () => {
  const sent = mockFetch({
    [READ]: [refusal(403, 'cross_origin'), refusal(500, 'internal_error', { event_id: 'EV-1' })],
  });
  const { reported, write } = setup();
  await write();
  await write();
  expect(reported).toEqual([
    { status: 403, code: 'cross_origin', message: 'refused: cross_origin' },
    { status: 500, code: 'internal_error', message: 'refused: internal_error', eventId: 'EV-1' },
  ]);
  expect(sent).toHaveLength(2);
});

test('no answer at all is one more kind of failure, not an exception', async () => {
  mockFetch({ [READ]: new TypeError('offline') });
  const { reported, write } = setup();
  const { error } = await write();
  expect(error).toBeDefined();
  expect(reported.map((failure) => failure.code)).toEqual(['unreachable']);
});
