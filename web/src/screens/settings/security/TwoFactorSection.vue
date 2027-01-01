<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Settings → Security → two-factor authentication: set up, new recovery codes, turn off.
 *
 * Which factor the member has (`local` or `hosted`) comes from `GET /auth/mfa`; a
 * hosted one asks for the login password before the setup and at every check the
 * server makes. The server counts wrong answers and locks the prompts; this screen
 * only shows what it answers. The key and the recovery codes are held only while
 * their dialog is open. A setup closed before its code was confirmed is dropped.
 */
import { Notify } from 'quasar';
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue';
import { api } from '../../../api/client';
import { useFieldErrors } from '../../../components/fieldErrors';
import FormDialog from '../../../components/FormDialog.vue';
import LoadFailed from '../../../components/LoadFailed.vue';
import type { components } from '../../../generated/api';
import { t, tPlural } from '../../../i18n';
import StepUpDialog from '../StepUpDialog.vue';

type Status = components['schemas']['MfaStatusResponse'];
type Enrolment = components['schemas']['MfaEnrolmentResponse'];

const status = ref<Status | null>(null);
const failed = ref(false);
const stepUp = ref<InstanceType<typeof StepUpDialog> | null>(null);
const hosted = computed(() => status.value?.factor === 'hosted');

async function load(): Promise<void> {
  const { data } = await api.GET('/api/v1/auth/mfa');
  failed.value = data === undefined;
  if (data !== undefined) status.value = data;
}

onMounted(load);

const since = computed(() => status.value?.enabled_at?.slice(0, 10) ?? '');

// ── Setting up ──────────────────────────────────────────────────────────────

const passwordOpen = ref(false);
const begin = reactive({ password: '' });
const passwordErrors = useFieldErrors(['password'], passwordOpen);

const setupOpen = ref(false);
const enrolment = ref<Enrolment | null>(null);
const confirmForm = reactive({ code: '' });
const setupErrors = useFieldErrors(['code'], setupOpen);
let confirmed = false;

const qrSource = computed(() =>
  enrolment.value === null
    ? ''
    : `data:image/svg+xml;charset=utf-8,${encodeURIComponent(enrolment.value.qr_svg)}`,
);

/** A request of the card's buttons is running: a second click waits for it. */
const busy = ref(false);

async function once(act: () => Promise<unknown>): Promise<void> {
  if (busy.value) return;
  busy.value = true;
  try {
    await act();
  } finally {
    busy.value = false;
  }
}

function startSetup(): void {
  if (hosted.value) passwordOpen.value = true;
  else void once(() => requestEnrolment(null));
}

async function requestEnrolment(password: string | null): Promise<boolean> {
  const { data, response } = await api.POST('/api/v1/auth/mfa/enrolment', {
    body: { password },
  });
  if (data === undefined) {
    // 409: turned on in another tab meanwhile; the card catches up.
    if (response.status === 409) void load();
    return false;
  }
  enrolment.value = data;
  confirmed = false;
  confirmForm.code = '';
  setupOpen.value = true;
  return true;
}

async function savePassword(): Promise<boolean> {
  passwordErrors.clear();
  const started = await requestEnrolment(begin.password);
  begin.password = '';
  return started;
}

async function saveCode(): Promise<boolean> {
  setupErrors.clear();
  const { data, response } = await api.POST('/api/v1/auth/mfa/enrolment/confirm', {
    body: { code: confirmForm.code },
  });
  confirmForm.code = '';
  if (data === undefined) {
    // 409: the setup is gone (another tab, or too old). No code helps; the toast
    // says so, the dialog closes and the card catches up.
    if (response.status !== 409) return false;
    void load();
    return true;
  }
  confirmed = true;
  Notify.create({ type: 'positive', message: t('settings.mfa_enabled_notify') });
  showCodes(data.codes);
  void load();
  return true;
}

function abandonSetup(): void {
  enrolment.value = null;
  if (!confirmed) void api.DELETE('/api/v1/auth/mfa/enrolment');
}

// The key leaves memory with the dialog; an unconfirmed factor leaves the server.
// The dialog cannot close while its code is being checked (`FormDialog`).
watch(setupOpen, (now) => {
  if (!now) abandonSetup();
});

// Leaving the page with the dialog open is a close as well.
onBeforeUnmount(() => {
  if (setupOpen.value) abandonSetup();
});

// A typed password is held only while its dialog is open.
watch(passwordOpen, (now) => {
  if (!now) begin.password = '';
});

// ── Recovery codes ──────────────────────────────────────────────────────────

const codesOpen = ref(false);
const codes = ref<string[]>([]);

function showCodes(fresh: string[]): void {
  codes.value = fresh;
  codesOpen.value = true;
}

watch(codesOpen, (now) => {
  if (!now) codes.value = [];
});

async function reissue(): Promise<void> {
  await once(async () => {
    const answer = await stepUp.value?.run((middleware) =>
      api.POST('/api/v1/auth/mfa/recovery-codes', { middleware }),
    );
    if (answer?.data !== undefined) showCodes(answer.data.codes);
    void load();
  });
}

async function copyCodes(): Promise<void> {
  await navigator.clipboard.writeText(codes.value.join('\n'));
}

// ── Turning off ─────────────────────────────────────────────────────────────

const disableOpen = ref(false);
const disableForm = reactive({ password: '', code: '' });
const disableErrors = useFieldErrors(['password', 'code'], disableOpen);

function resetDisable(): void {
  disableErrors.clear();
  disableForm.password = '';
  disableForm.code = '';
}

watch(disableOpen, (now) => {
  if (!now) resetDisable();
});

async function saveDisable(): Promise<boolean> {
  disableErrors.clear();
  const { response } = await api.POST('/api/v1/auth/mfa/disable', {
    body: { password: disableForm.password, code: disableForm.code },
  });
  disableForm.code = '';
  if (!response.ok) {
    if (response.status === 409) void load();
    return false;
  }
  disableForm.password = '';
  Notify.create({ type: 'positive', message: t('settings.mfa_disabled_notify') });
  void load();
  return true;
}
</script>

<template>
  <section class="k-surface two-factor" data-testid="two-factor-section">
    <div class="spa-row">
      <q-icon name="phonelink_lock" color="primary" size="sm" />
      <h3 class="spa-text-heading k-heading">{{ t('settings.mfa_title') }}</h3>
    </div>
    <p class="spa-text-small k-muted">{{ t('settings.mfa_hint') }}</p>
    <template v-if="status">
      <div v-if="status.reenrolment_required" class="spa-row" data-testid="mfa-reenrol">
        <q-icon name="warning" color="warning" size="sm" />
        <span class="spa-text-body">{{ t('settings.mfa_reenrol_required') }}</span>
      </div>
      <div class="spa-row" data-testid="mfa-status">
        <q-icon
          :name="status.enabled ? 'verified_user' : 'gpp_maybe'"
          :color="status.enabled ? 'positive' : 'warning'"
          size="sm"
        />
        <template v-if="status.enabled">
          <span class="spa-text-body">{{ t('settings.mfa_status_enabled', { date: since }) }}</span>
          <span class="spa-text-small k-muted">
            {{
              tPlural('settings.mfa_recovery_remaining', status.recovery_codes_remaining, {
                count: status.recovery_codes_remaining,
              })
            }}
          </span>
        </template>
        <span v-else class="spa-text-body">{{ t('settings.mfa_status_disabled') }}</span>
      </div>
      <div class="spa-row two-factor-actions">
        <q-btn
          v-if="!status.enabled"
          unelevated
          color="primary"
          icon="qr_code_2"
          :loading="busy"
          :label="t('settings.mfa_setup')"
          @click="startSetup"
        />
        <template v-else>
          <q-btn
            outline
            color="primary"
            icon="password"
            :loading="busy"
            :label="t('settings.mfa_recovery_codes')"
            @click="reissue"
          />
          <q-btn
            flat
            color="negative"
            icon="lock_open"
            :label="t('settings.mfa_disable')"
            @click="disableOpen = true"
          />
        </template>
      </div>
    </template>
    <load-failed v-else-if="failed" @retry="load" />

    <form-dialog
      v-model="passwordOpen"
      :width="400"
      :title="t('settings.mfa_setup_title')"
      :save="savePassword"
      :action="{ label: t('settings.mfa_continue') }"
      @reset="begin.password = ''"
    >
      <p class="spa-text-small k-muted">{{ t('settings.mfa_setup_password_hint') }}</p>
      <q-input
        v-model="begin.password"
        autofocus
        type="password"
        autocomplete="current-password"
        :label="t('settings.mfa_password')"
        v-bind="passwordErrors.errorProps('password')"
      />
    </form-dialog>

    <form-dialog
      v-model="setupOpen"
      :width="440"
      :title="t('settings.mfa_setup_title')"
      :save="saveCode"
      :action="{ label: t('settings.mfa_confirm') }"
      @reset="setupErrors.clear()"
    >
      <template v-if="enrolment">
        <p class="spa-text-small k-muted">{{ t('settings.mfa_setup_step_scan') }}</p>
        <img
          class="two-factor-qr"
          :src="qrSource"
          :alt="t('settings.mfa_setup_step_scan')"
          data-testid="mfa-qr"
        />
        <p class="spa-text-small k-muted">{{ t('settings.mfa_setup_manual') }}</p>
        <p class="spa-text-body k-mono two-factor-secret" data-testid="mfa-secret">
          {{ enrolment.secret }}
        </p>
        <p class="spa-text-body">{{ t('settings.mfa_setup_confirm_hint') }}</p>
      </template>
      <q-input
        v-model="confirmForm.code"
        autofocus
        autocomplete="one-time-code"
        :label="t('settings.mfa_code')"
        v-bind="setupErrors.errorProps('code')"
      />
    </form-dialog>

    <q-dialog v-model="codesOpen" :aria-label="t('settings.mfa_recovery_title')">
      <q-card class="two-factor-codes">
        <h2 class="spa-text-heading">{{ t('settings.mfa_recovery_title') }}</h2>
        <p class="spa-text-small k-muted">{{ t('settings.mfa_recovery_hint') }}</p>
        <ul class="two-factor-code-list" data-testid="mfa-recovery-codes">
          <li v-for="code in codes" :key="code" class="spa-text-body k-mono">{{ code }}</li>
        </ul>
        <div class="spa-dialog-actions">
          <q-btn
            outline
            color="primary"
            icon="content_copy"
            :label="t('settings.mfa_copy_codes')"
            @click="copyCodes"
          />
          <q-btn v-close-popup flat color="primary" :label="t('common.close')" />
        </div>
      </q-card>
    </q-dialog>

    <form-dialog
      v-model="disableOpen"
      :width="400"
      :title="t('settings.mfa_disable_title')"
      :save="saveDisable"
      :action="{ label: t('settings.mfa_disable') }"
      @reset="resetDisable"
    >
      <p class="spa-text-small k-muted">
        {{ t(hosted ? 'settings.mfa_disable_hint_hosted' : 'settings.mfa_disable_hint') }}
      </p>
      <q-input
        v-model="disableForm.password"
        autofocus
        type="password"
        autocomplete="current-password"
        :label="t('settings.mfa_password')"
        v-bind="disableErrors.errorProps('password')"
      />
      <q-input
        v-model="disableForm.code"
        autocomplete="one-time-code"
        :label="t('settings.mfa_code')"
        v-bind="disableErrors.errorProps('code')"
      />
    </form-dialog>

    <step-up-dialog ref="stepUp" />
  </section>
</template>

<style scoped>
.two-factor {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 20px;
  border-radius: 12px;
}
.two-factor p {
  margin: 0;
}
.two-factor-actions {
  flex-wrap: wrap;
}
.two-factor-qr {
  width: 192px;
  height: 192px;
  align-self: center;
}
.two-factor-secret {
  word-break: break-all;
  user-select: all;
}
.two-factor-codes {
  display: flex;
  flex-direction: column;
  gap: 12px;
  width: 440px;
  padding: 16px;
}
.two-factor-code-list {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 4px 24px;
  margin: 0;
  padding: 0;
  list-style: none;
  user-select: all;
}
</style>
