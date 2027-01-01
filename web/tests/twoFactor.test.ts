// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { Notify, Quasar } from 'quasar';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { connectApi } from '../src/api/client';
import { loadLanguage } from '../src/i18n';
import { reportFailure } from '../src/report';
import TwoFactorSection from '../src/screens/settings/security/TwoFactorSection.vue';
import { useSessionStore } from '../src/stores/session';
import { bodyOf, mockFetch, refusal, session, type SentRequest } from './support';

const MFA = '/api/v1/auth/mfa';
const ENROLMENT = `${MFA}/enrolment`;
const CONFIRM = `${ENROLMENT}/confirm`;
const DISABLE = `${MFA}/disable`;
const CODES = ['AAAA-BBBB-1', 'AAAA-BBBB-2'];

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
    enabled: false,
    enabled_at: null,
    recovery_codes_remaining: 0,
    reenrolment_required: false,
    step_up_due: false,
    factor: 'local',
    ...changes,
  });
}

const ON = { enabled: true, enabled_at: '2026-11-02T09:00:00Z', recovery_codes_remaining: 10 };

function enrolment(): Response {
  return Response.json(
    { secret: 'JBSWY3DPEHPK3PXP', uri: 'otpauth://totp/x', qr_svg: '<svg></svg>' },
    { status: 201 },
  );
}

beforeEach(async () => {
  await loadLanguage('en');
});

const mounted: { unmount: () => void }[] = [];

afterEach(() => {
  // A section left mounted would keep claiming the errors of its open form.
  for (const wrapper of mounted.splice(0)) wrapper.unmount();
  document.body.innerHTML = '';
});

async function mountSection(answers: Parameters<typeof mockFetch>[0]): Promise<SentRequest[]> {
  const sent = mockFetch(answers);
  const pinia = createPinia();
  setActivePinia(pinia);
  useSessionStore().replace(session({ language: 'en' }));
  const wrapper = mount(TwoFactorSection, {
    attachTo: document.body,
    global: { plugins: [pinia, [Quasar, { plugins: { Notify } }]] },
  });
  mounted.push(wrapper);
  vi.spyOn(Notify, 'create').mockImplementation(() => () => undefined);
  await flushPromises();
  return sent;
}

function button(label: string): HTMLButtonElement {
  const found = [...document.querySelectorAll<HTMLButtonElement>('button')].find((each) =>
    each.textContent?.includes(label),
  );
  if (found === undefined) throw new Error(`No button "${label}"`);
  return found;
}

async function click(label: string): Promise<void> {
  button(label).click();
  await flushPromises();
}

async function fill(label: string, value: string): Promise<void> {
  const input = document.querySelector<HTMLInputElement>(`.q-dialog [aria-label="${label}"]`);
  if (input === null) throw new Error(`No field "${label}"`);
  input.value = value;
  input.dispatchEvent(new Event('input'));
  await flushPromises();
}

async function submit(): Promise<void> {
  document
    .querySelector('.q-dialog form')
    ?.dispatchEvent(new Event('submit', { cancelable: true }));
  await flushPromises();
}

function sentTo(sent: SentRequest[], path: string, method = 'POST'): SentRequest[] {
  return sent.filter((request) => request.method === method && request.path === path);
}

test('setting up shows the key, and a right code hands over the recovery codes', async () => {
  const sent = await mountSection({
    [MFA]: [mfa(), mfa(ON)],
    [ENROLMENT]: enrolment(),
    [CONFIRM]: Response.json({ codes: CODES }),
  });
  expect(document.querySelector('[data-testid="mfa-status"]')?.textContent).toContain('Off');
  await click('Set up');
  expect(document.querySelector('[data-testid="mfa-secret"]')?.textContent).toContain(
    'JBSWY3DPEHPK3PXP',
  );
  expect(document.querySelector('[data-testid="mfa-qr"]')?.getAttribute('src')).toMatch(
    /^data:image\/svg\+xml/,
  );
  const [begun] = sentTo(sent, ENROLMENT);
  expect(JSON.parse(await bodyOf(begun as SentRequest))).toEqual({ password: null });

  await fill('Code', '123456');
  await submit();
  expect(document.querySelector('[data-testid="mfa-recovery-codes"]')?.textContent).toContain(
    'AAAA-BBBB-2',
  );
  expect(document.querySelector('[data-testid="mfa-status"]')?.textContent).toContain(
    '10 recovery codes left',
  );
  expect(sentTo(sent, ENROLMENT, 'DELETE')).toHaveLength(0);
});

test('a setup closed before its code is dropped on the server', async () => {
  const sent = await mountSection({
    [MFA]: mfa(),
    [ENROLMENT]: [enrolment(), new Response(null, { status: 204 })],
  });
  await click('Set up');
  await click('Cancel');
  await vi.waitFor(() => expect(sentTo(sent, ENROLMENT, 'DELETE')).toHaveLength(1));
});

test('leaving the page with the setup open drops it on the server', async () => {
  const sent = await mountSection({
    [MFA]: mfa(),
    [ENROLMENT]: [enrolment(), new Response(null, { status: 204 })],
  });
  await click('Set up');
  for (const wrapper of mounted.splice(0)) wrapper.unmount();
  await vi.waitFor(() => expect(sentTo(sent, ENROLMENT, 'DELETE')).toHaveLength(1));
});

test('new recovery codes ask for a code first when one is due', async () => {
  const sent = await mountSection({ [MFA]: mfa({ ...ON, step_up_due: true }) });
  await click('Recovery codes');
  expect(document.querySelector('[data-testid="step-up-code"]')).not.toBeNull();
  expect(sentTo(sent, `${MFA}/recovery-codes`)).toHaveLength(0);
});

test('a double click starts one setup', async () => {
  const sent = await mountSection({ [MFA]: mfa(), [ENROLMENT]: enrolment() });
  button('Set up').click();
  button('Set up').click();
  await flushPromises();
  expect(sentTo(sent, ENROLMENT)).toHaveLength(1);
});

test('a setup gone stale closes its dialog', async () => {
  const sent = await mountSection({
    [MFA]: mfa(),
    [ENROLMENT]: [enrolment(), new Response(null, { status: 204 })],
    [CONFIRM]: refusal(409, 'conflict', { message_key: 'settings.mfa_stale' }),
  });
  await click('Set up');
  await fill('Code', '123456');
  await submit();
  await vi.waitFor(() => expect(document.querySelector('[data-testid="mfa-secret"]')).toBeNull());
  expect(sentTo(sent, MFA, 'GET').length).toBeGreaterThan(1);
});

test('a hosted factor asks for the password before the setup', async () => {
  const sent = await mountSection({
    [MFA]: mfa({ factor: 'hosted' }),
    [ENROLMENT]: enrolment(),
  });
  await click('Set up');
  expect(sentTo(sent, ENROLMENT)).toHaveLength(0);
  await fill('Password', 'correct horse');
  await submit();
  const [begun] = sentTo(sent, ENROLMENT);
  expect(JSON.parse(await bodyOf(begun as SentRequest))).toEqual({ password: 'correct horse' });
  expect(document.querySelector('[data-testid="mfa-secret"]')).not.toBeNull();
});

test('a wrong answer to turn it off stands at the code and empties it', async () => {
  const sent = await mountSection({
    [MFA]: mfa(ON),
    [DISABLE]: refusal(422, 'mfa_disable_failed', {
      field: 'code',
      message_key: 'settings.mfa_disable_failed',
    }),
  });
  await click('Turn off');
  await fill('Password', 'not it');
  await fill('Code', '000000');
  await submit();
  expect(sentTo(sent, DISABLE)).toHaveLength(1);
  const dialog = document.querySelector('.q-dialog');
  expect(dialog?.textContent).toContain('That password or code is not right.');
  expect(dialog?.querySelector<HTMLInputElement>('[aria-label="Code"]')?.value).toBe('');
});
