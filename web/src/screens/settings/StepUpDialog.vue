<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Asks for a second-factor code again before a sensitive action (step-up).
 *
 * Put one in the section that needs it, keep a template ref, and send the request
 * through `run`, with the `middleware` it hands over:
 *
 *     const done = await stepUp.value?.run((middleware) =>
 *       api.POST('/api/v1/session/sign-out-everywhere', { middleware }),
 *     );
 *
 * `run` asks for a code first when `GET /auth/mfa` says one is due. When the server
 * still answers 403 `step_up_required` (the proof went stale meanwhile), that refusal
 * is not shown: the dialog asks for a code, and the request is sent once more. It
 * answers `null` when the member cancels. `ensure` and `prove` are the two halves,
 * for a caller that needs them apart.
 *
 * The server checks and counts every answer (`POST /session/step-up`): a wrong code
 * stands at its field, a locked prompt is a toast with the seconds left. A hosted
 * factor asks for the login password as well. Cancel answers false.
 */
import type { Middleware } from 'openapi-fetch';
import { computed, reactive, ref, watch } from 'vue';
import { api } from '../../api/client';
import { onRefusal } from '../../api/session';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';

type Factor = components['schemas']['MfaStatusResponse']['factor'];

const open = ref(false);
const factor = ref<Factor>('local');
const form = reactive({ code: '', password: '' });
const hosted = computed(() => factor.value === 'hosted');
const { clear, errorProps } = useFieldErrors(['code', 'password'], open);

let settle: ((passed: boolean) => void) | null = null;

function finish(passed: boolean): void {
  const waiting = settle;
  settle = null;
  waiting?.(passed);
}

// Closed any other way than by a right answer: the action does not go ahead.
// Closed at all: no secret stays in the page.
watch(open, (now) => {
  if (now) return;
  forget();
  finish(false);
});

function forget(): void {
  form.code = '';
  form.password = '';
}

function ask(): Promise<boolean> {
  finish(false);
  open.value = true;
  return new Promise((resolve) => {
    settle = resolve;
  });
}

/** True when the action may go ahead: no code is due, or a right one was given. */
async function ensure(): Promise<boolean> {
  const { data } = await api.GET('/api/v1/auth/mfa');
  if (data === undefined) return false;
  if (!data.step_up_due) return true;
  factor.value = data.factor;
  return ask();
}

/** Ask for a code even if the last answer said none was due. */
async function prove(): Promise<boolean> {
  const { data } = await api.GET('/api/v1/auth/mfa');
  if (data === undefined) return false;
  factor.value = data.factor;
  return ask();
}

/**
 * Sends a request that needs a fresh step-up: asks first when a code is due, and
 * once more after a `step_up_required` refusal. `null` when the member cancels.
 */
async function run<R extends { response: Response }>(
  send: (middleware: Middleware[]) => Promise<R>,
): Promise<R | null> {
  if (!(await ensure())) return null;
  let stale = false;
  const first = await send([onRefusal('step_up_required', () => (stale = true))]);
  if (!stale) return first;
  if (!(await prove())) return null;
  return send([]);
}

function reset(): void {
  clear();
  forget();
}

async function save(): Promise<boolean> {
  clear();
  const { response } = await api.POST('/api/v1/session/step-up', {
    body: { code: form.code, password: hosted.value ? form.password : null },
  });
  if (response.ok) {
    finish(true);
    return true;
  }
  // 409: the factor was turned off meanwhile. No code can help; the toast says why.
  if (response.status === 409) return true;
  forget();
  return false;
}

defineExpose({ run, ensure, prove });
</script>

<template>
  <form-dialog
    v-model="open"
    :width="400"
    :title="t('settings.mfa_step_up_title')"
    :save="save"
    :action="{ label: t('settings.mfa_confirm') }"
    @reset="reset"
  >
    <p class="spa-text-small k-muted">
      {{ t(hosted ? 'settings.mfa_step_up_hint_hosted' : 'settings.mfa_step_up_hint') }}
    </p>
    <q-input
      v-if="hosted"
      v-model="form.password"
      type="password"
      autocomplete="current-password"
      :label="t('settings.mfa_password')"
      data-testid="step-up-password"
      v-bind="errorProps('password')"
    />
    <q-input
      v-model="form.code"
      autofocus
      autocomplete="one-time-code"
      :label="t('settings.mfa_code')"
      data-testid="step-up-code"
      v-bind="errorProps('code')"
    />
  </form-dialog>
</template>
