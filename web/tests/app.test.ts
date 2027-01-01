// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises } from '@vue/test-utils';
import { beforeEach, expect, test, vi } from 'vitest';
import { createMemoryHistory } from 'vue-router';
import { createAppRouter } from '../src/router';
import { bodyOf, mockFetch, refusal, session, type SentRequest } from './support';

const leave = vi.hoisted(() => vi.fn());
vi.mock('../src/browser', () => ({
  leave,
  holdForSignOut: vi.fn(),
  reload: vi.fn(),
  currentPath: () => '/budgets',
}));

const reminder = {
  id: 3,
  title: 'Przypomnienie',
  body: 'Na 2026-12-24',
  link: '/wizard/gifts',
  target_date: '2026-12-24',
  read_at: null,
};
const shellAnswers = {
  '/api/v1/session': Response.json(session()),
  '/api/v1/notifications/': Response.json([reminder]),
  '/api/v1/health': Response.json({ version: '1.2.3' }),
};

/** A module registry per test: the client keeps the middleware it was given. */
async function open(answers: Parameters<typeof mockFetch>[0]) {
  const sent = mockFetch(answers);
  const router = createAppRouter({}, createMemoryHistory());
  await router.push('/budgets');
  const { start } = await import('../src/app');
  await start(router);
  await flushPromises();
  return { sent, router };
}

function find(selector: string): HTMLElement {
  const element = document.querySelector<HTMLElement>(selector);
  if (element === null) throw new Error(`Nothing matches ${selector}`);
  return element;
}

beforeEach(() => {
  vi.resetModules();
  leave.mockReset();
  sessionStorage.clear();
  document.documentElement.lang = 'pl';
  document.body.className = '';
  document.body.innerHTML = '<div id="app"></div>';
});

test("the shell speaks the member's language and wears their theme", async () => {
  await open(shellAnswers);
  expect(find('nav[aria-label="Nawigacja"]')).toBeDefined();
  expect(find('[data-tab="nav.tab_more"]').textContent).toContain('Więcej');
  expect(document.body.classList.contains('body--dark')).toBe(true);
  expect(find('.k-nav-item .q-icon').classList).toContain('material-icons-outlined');
  expect(find('.k-avatar').textContent).toContain('AN');
});

test('light mode and English follow the session as well', async () => {
  await open({
    ...shellAnswers,
    '/api/v1/session': Response.json(session({ language: 'en', dark_mode: false })),
  });
  expect(find('nav[aria-label="Navigation"]')).toBeDefined();
  expect(document.body.classList.contains('body--dark')).toBe(false);
});

test("the page keeps the language the server wrote, not Quasar's en-US", async () => {
  document.documentElement.lang = 'en';
  await open({
    ...shellAnswers,
    '/api/v1/session': Response.json(session({ language: 'en' })),
  });
  expect(document.documentElement.lang).toBe('en');
});

test('a link to a screen that is not ported is an ordinary link', async () => {
  await open(shellAnswers);
  const link = find('.k-nav-item[aria-label="Budżety"]');
  expect(link.tagName).toBe('A');
  expect(link.getAttribute('href')).toBe('/budgets');
  expect(link.getAttribute('aria-current')).toBe('page');
});

test('the bell counts what is unread, and opening one marks it read first', async () => {
  const { sent } = await open({
    ...shellAnswers,
    '/api/v1/notifications/3/read': new Response(null, { status: 204 }),
  });
  expect(find('[data-testid="notification-badge"]').textContent).toBe('1');
  find('[data-testid="notification-bell"]').click();
  await flushPromises();
  find('[data-testid="notification-open-3"]').click();
  await flushPromises();
  expect(sent.slice(-2)).toEqual([
    { method: 'POST', path: '/api/v1/notifications/3/read', csrf: 'token-1' },
    // Read again, so that a page of the SPA, which keeps the bell, stops counting it.
    { method: 'GET', path: '/api/v1/notifications/', csrf: null },
  ]);
  expect(leave).toHaveBeenCalledExactlyOnceWith('/wizard/gifts');
});

test('a signed-out visitor goes to the login page and nothing is drawn', async () => {
  await open({ '/api/v1/session': refusal(401, 'unauthorized') });
  expect(leave).toHaveBeenCalledExactlyOnceWith('/login?redirect_to=%2Fbudgets');
  expect(find('#app').innerHTML).toBe('');
});

test('a browser that the login page sends straight back is told, not sent again', async () => {
  vi.spyOn(console, 'error').mockReturnValue();
  await open({ '/api/v1/session': refusal(401, 'unauthorized') });
  await open({ '/api/v1/session': refusal(401, 'unauthorized') });
  expect(leave).toHaveBeenCalledOnce();
  expect(find('[data-testid="boot-error"]')).toBeDefined();
});

test('a locked family goes to the unlock page', async () => {
  await open({ '/api/v1/session': Response.json(session({ locked: true })) });
  expect(leave).toHaveBeenCalledExactlyOnceWith('/unlock?redirect_to=%2Fbudgets');
});

test("a session that cannot be read is said so, in the page's language", async () => {
  vi.spyOn(console, 'error').mockReturnValue();
  await open({ '/api/v1/session': refusal(500, 'internal_error') });
  expect(find('[data-testid="boot-error"]').textContent).toContain('Nie udało się wczytać Kalety');
});

/** The last request, once the page has reacted to a click on `element`. */
async function sentBy(sent: readonly SentRequest[], element: HTMLElement) {
  element.click();
  await flushPromises();
  return sent.at(-1);
}

test('signing out ends the session, then leaves for the login page', async () => {
  const ended = new Response(null, { status: 204 });
  const { sent } = await open({
    ...shellAnswers,
    '/api/v1/session': [Response.json(session()), ended],
  });
  find('.k-avatar').click();
  await flushPromises();
  const item = [...document.querySelectorAll<HTMLElement>('.q-menu .q-item')].at(-1);
  if (item === undefined) throw new Error('No menu');
  expect(item.textContent).toBe('Wyloguj');
  expect(await sentBy(sent, item)).toEqual({
    method: 'DELETE',
    path: '/api/v1/session',
    csrf: 'token-1',
  });
  expect(leave).toHaveBeenCalledExactlyOnceWith('/login');
});

test.each(['[data-testid="dark-toggle"]', '[data-drawer-mini-toggle]'])(
  'the choice made with %s is saved',
  async (toggle) => {
    const { sent } = await open(shellAnswers);
    expect(await sentBy(sent, find(toggle))).toEqual({
      method: 'PATCH',
      path: '/api/v1/session',
      csrf: 'token-1',
    });
  },
);

test('two quick clicks are saved one after the other, so the last one wins', async () => {
  await open(shellAnswers);
  const answers: (() => void)[] = [];
  const send = vi.fn(
    () =>
      new Promise((resolve) => answers.push(() => resolve(new Response(null, { status: 204 })))),
  );
  vi.stubGlobal('fetch', send);
  find('[data-testid="dark-toggle"]').click();
  find('[data-testid="dark-toggle"]').click();
  await flushPromises();
  expect(send).toHaveBeenCalledOnce();
  answers[0]?.();
  await vi.waitFor(() => expect(send).toHaveBeenCalledTimes(2));
});

test('a demo instance says so, and the notice once closed stays closed', async () => {
  const { sent } = await open({
    ...shellAnswers,
    '/api/v1/session': Response.json(session({ demo_banner: true })),
  });
  const notice = find('.k-info-banner');
  expect(notice.textContent).toContain('Instancja demo');
  const closed = await sentBy(sent, find('.k-info-banner button'));
  expect(closed).toEqual({ method: 'PATCH', path: '/api/v1/session', csrf: 'token-1' });
  expect(JSON.parse(await bodyOf(closed as SentRequest))).toEqual({ demo_banner_dismissed: true });
  expect(document.querySelector('.k-info-banner')).toBeNull();
});

test('an ordinary instance shows no demo notice', async () => {
  await open(shellAnswers);
  expect(document.querySelector('.k-info-banner')).toBeNull();
});

test('an administrator of an instance with API docs gets both below the index', async () => {
  await open({
    ...shellAnswers,
    '/api/v1/session': Response.json(session({ instance_admin: true, api_docs: true })),
  });
  const docs = find('.k-nav-item[aria-label="Dokumentacja API"]');
  expect(docs.getAttribute('href')).toBe('/api-docs');
  expect(docs.getAttribute('target')).toBe('_blank');
  expect(docs.getAttribute('rel')).toBe('noopener');
  const admin = find('.k-nav-item[aria-label="Administracja"]');
  expect(admin.tagName).toBe('A');
  expect(admin.getAttribute('href')).toBe('/admin');
  expect(admin.getAttribute('target')).toBeNull();
  expect(document.querySelector('.nav-rule--tail')).not.toBeNull();
});

test('a member of an instance without API docs gets neither, nor the rule', async () => {
  await open(shellAnswers);
  expect(document.querySelector('.k-nav-item[aria-label="Dokumentacja API"]')).toBeNull();
  expect(document.querySelector('.k-nav-item[aria-label="Administracja"]')).toBeNull();
  expect(document.querySelector('.nav-rule--tail')).toBeNull();
});
