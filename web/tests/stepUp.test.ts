// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { api, connectApi } from '../src/api/client';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import StepUpDialog from '../src/screens/settings/StepUpDialog.vue';
import { useSessionStore } from '../src/stores/session';
import { bodyOf, mockFetch, refusal, session, type SentRequest } from './support';

const MFA = '/api/v1/auth/mfa';
const STEP_UP = '/api/v1/session/step-up';

connectApi({
  current: () => session(),
  replace: vi.fn(),
  report: reportFailure,
  path: () => '/settings/security',
  leave: vi.fn(),
  reload: vi.fn(),
});

function mfa(changes: object = {}): Response {
  return Response.json({
    enabled: true,
    enabled_at: '2026-11-02T09:00:00Z',
    recovery_codes_remaining: 10,
    reenrolment_required: false,
    step_up_due: true,
    factor: 'local',
    ...changes,
  });
}

const notify = vi.fn<(options: string | { message?: unknown }) => void>();

beforeEach(async () => {
  await loadLanguage('en');
  notify.mockClear();
});

afterEach(() => {
  document.body.innerHTML = '';
});

function open(answers: Parameters<typeof mockFetch>[0]) {
  const sent = mockFetch(answers);
  const pinia = createPinia();
  setActivePinia(pinia);
  useSessionStore().replace(session({ language: 'en' }));
  const dialog = mount(StepUpDialog, {
    attachTo: document.body,
    global: { plugins: [pinia, [Quasar, { plugins: { Notify } }]] },
  });
  vi.spyOn(Notify, 'create').mockImplementation((options) => {
    notify(typeof options === 'string' ? options : { message: options.message });
    return () => undefined;
  });
  return { sent, dialog };
}

async function fill(label: string, value: string): Promise<void> {
  const input = document.querySelector<HTMLInputElement>(`[aria-label="${label}"]`);
  if (input === null) throw new Error(`No field "${label}"`);
  input.value = value;
  input.dispatchEvent(new Event('input'));
  await flushPromises();
}

async function submit(): Promise<void> {
  document.querySelector('form')?.dispatchEvent(new Event('submit', { cancelable: true }));
  await flushPromises();
}

function posts(sent: SentRequest[]): SentRequest[] {
  return sent.filter((request) => request.method === 'POST' && request.path === STEP_UP);
}

test('with no code due the action goes ahead at once', async () => {
  const { sent, dialog } = open({ [MFA]: mfa({ step_up_due: false }) });
  await expect(dialog.vm.ensure()).resolves.toBe(true);
  expect(posts(sent)).toHaveLength(0);
  expect(document.querySelector('.q-dialog')).toBeNull();
});

test('a right code is sent with the proof and lets the action go ahead', async () => {
  const { sent, dialog } = open({ [MFA]: mfa(), [STEP_UP]: new Response(null, { status: 204 }) });
  const passed = dialog.vm.ensure();
  await flushPromises();
  expect(document.querySelector('[data-testid="step-up-password"]')).toBeNull();
  await fill('Code', '123456');
  await submit();
  await expect(passed).resolves.toBe(true);
  const [post] = posts(sent);
  expect(post?.csrf).toBe('token-1');
  expect(JSON.parse(await bodyOf(post as SentRequest))).toEqual({
    code: '123456',
    password: null,
  });
});

test('a wrong code stands at its field and the dialog stays open', async () => {
  const { sent, dialog } = open({
    [MFA]: mfa(),
    [STEP_UP]: refusal(422, 'step_up_failed', {
      field: 'code',
      message_key: 'errors.session.step_up_failed',
    }),
  });
  void dialog.vm.ensure();
  await flushPromises();
  await fill('Code', '000000');
  await submit();
  expect(posts(sent)).toHaveLength(1);
  expect(document.querySelector('.q-dialog')?.textContent).toContain('That code is not right.');
  expect(notify).not.toHaveBeenCalled();
});

test('a locked prompt says how long to wait', async () => {
  const { dialog } = open({
    [MFA]: mfa(),
    [STEP_UP]: refusal(429, 'too_many_attempts', {
      message_key: 'errors.session.too_many_attempts',
      params: { seconds: '840' },
    }),
  });
  void dialog.vm.ensure();
  await flushPromises();
  await fill('Code', '000000');
  await submit();
  expect(notify).toHaveBeenCalledWith({
    message: 'Too many wrong tries. Try again in 840 seconds.',
  });
});

test('a hosted factor asks for the password as well', async () => {
  const { sent, dialog } = open({
    [MFA]: mfa({ factor: 'hosted' }),
    [STEP_UP]: new Response(null, { status: 204 }),
  });
  const passed = dialog.vm.prove();
  await flushPromises();
  await fill('Password', 'correct horse');
  await fill('Code', '654321');
  await submit();
  await expect(passed).resolves.toBe(true);
  const [post] = posts(sent);
  expect(JSON.parse(await bodyOf(post as SentRequest))).toEqual({
    code: '654321',
    password: 'correct horse',
  });
});

test('cancel keeps the action from going ahead', async () => {
  const { sent, dialog } = open({ [MFA]: mfa() });
  const passed = dialog.vm.ensure();
  await flushPromises();
  [...document.querySelectorAll<HTMLButtonElement>('.q-dialog button')]
    .find((button) => button.textContent?.includes('Cancel'))
    ?.click();
  await flushPromises();
  await expect(passed).resolves.toBe(false);
  expect(posts(sent)).toHaveLength(0);
});

test('a request refused for a stale proof is sent again after a right code', async () => {
  // Any write will do; the server of this test refuses its first try.
  const GUARDED = '/api/v1/session/getting-started/reset';
  const { sent, dialog } = open({
    [MFA]: [mfa({ step_up_due: false }), mfa()],
    [STEP_UP]: new Response(null, { status: 204 }),
    [GUARDED]: [refusal(403, 'step_up_required'), new Response(null, { status: 204 })],
  });
  const done = dialog.vm.run((middleware) => api.POST(GUARDED, { middleware }));
  await flushPromises();
  await fill('Code', '123456');
  await submit();
  const result = await done;
  expect(result?.response.status).toBe(204);
  expect(sent.filter((request) => request.path === GUARDED)).toHaveLength(2);
  expect(posts(sent)).toHaveLength(1);
  expect(notify).not.toHaveBeenCalled();
});

test('a wrong answer and a close leave no secret in the fields', async () => {
  const { dialog } = open({
    [MFA]: mfa({ factor: 'hosted' }),
    [STEP_UP]: refusal(422, 'step_up_failed', {
      message_key: 'errors.session.step_up_failed_hosted',
    }),
  });
  const passed = dialog.vm.ensure();
  await flushPromises();
  await fill('Password', 'not the one');
  await fill('Code', '111111');
  await submit();
  const value = (label: string) =>
    document.querySelector<HTMLInputElement>(`[aria-label="${label}"]`)?.value;
  expect([value('Password'), value('Code')]).toEqual(['', '']);
  await fill('Password', 'typed again');
  [...document.querySelectorAll<HTMLButtonElement>('.q-dialog button')]
    .find((button) => button.textContent?.includes('Cancel'))
    ?.click();
  await flushPromises();
  await expect(passed).resolves.toBe(false);
  const reopened = dialog.vm.prove();
  await flushPromises();
  expect(value('Password')).toBe('');
  void reopened;
});

test('a factor turned off meanwhile closes the dialog and says so', async () => {
  const { sent, dialog } = open({
    [MFA]: mfa(),
    [STEP_UP]: refusal(409, 'mfa_off', { message_key: 'errors.session.mfa_off' }),
  });
  const passed = dialog.vm.ensure();
  await flushPromises();
  await fill('Code', '123456');
  await submit();
  await expect(passed).resolves.toBe(false);
  expect(posts(sent)).toHaveLength(1);
  expect(notify).toHaveBeenCalledWith({
    message: 'Two-factor authentication is off now, so there is nothing to confirm.',
  });
  await vi.waitFor(() => expect(document.querySelector('.q-dialog form')).toBeNull());
});
