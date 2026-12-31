<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Settings → Privacy & diagnostics: what is encrypted on this install, the opt-out
 * from anonymous error events, the session's name for a report, and the member's
 * own reports, which they may withdraw.
 */
import { Notify } from 'quasar';
import { onMounted, ref, shallowRef } from 'vue';
import { api } from '../../../api/client';
import LoadFailed from '../../../components/LoadFailed.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { useShellStore } from '../../../stores/shell';
import EncryptionCard from './EncryptionCard.vue';
import MyReports from './MyReports.vue';

type Instance = components['schemas']['InstanceInfoResponse'];
type Privacy = components['schemas']['PrivacyPreferences'];

const shell = useShellStore();
const instance = shallowRef<Instance | null>(null);
const privacy = shallowRef<Privacy | null>(null);
const failed = ref(false);

async function load(): Promise<void> {
  failed.value = false;
  const [info, choices] = await Promise.all([
    api.GET('/api/v1/instance'),
    api.GET('/api/v1/session/privacy'),
  ]);
  if (info.data === undefined || choices.data === undefined) failed.value = true;
  instance.value = info.data ?? null;
  privacy.value = choices.data ?? null;
}

onMounted(load);

async function setEventsEnabled(enabled: boolean): Promise<void> {
  if (privacy.value === null) return;
  const before = privacy.value;
  privacy.value = { ...before, events_enabled: enabled };
  const { response } = await api.PUT('/api/v1/session/privacy', {
    body: { events_enabled: enabled },
  });
  if (!response.ok) {
    privacy.value = before;
    return;
  }
  Notify.create({ type: 'positive', message: t('settings.saved') });
}

async function copySessionRef(): Promise<void> {
  if (!privacy.value?.session_ref) return;
  await navigator.clipboard.writeText(privacy.value.session_ref);
  Notify.create({ type: 'positive', message: t('bugreport.copied') });
}

/** Debug only: the API fails on purpose, and the error tray shows its event id. */
async function triggerTestError(): Promise<void> {
  await api.POST('/api/v1/instance/debug/test-error');
}
</script>

<template>
  <div v-if="instance !== null && privacy !== null" class="privacy-panel">
    <encryption-card :enabled="instance.encryption_enabled" />
    <section class="k-surface privacy-card">
      <div class="spa-row">
        <q-icon name="shield" color="primary" size="sm" />
        <h3 class="spa-text-heading k-heading">{{ t('settings.privacy_title') }}</h3>
      </div>
      <p class="spa-text-small k-muted">{{ t('settings.privacy_hint') }}</p>
      <q-toggle
        :model-value="privacy.events_enabled"
        :label="t('settings.events_enabled')"
        @update:model-value="setEventsEnabled"
      />
    </section>
    <section class="k-surface privacy-card">
      <div class="spa-row">
        <q-icon name="bug_report" color="primary" size="sm" />
        <h3 class="spa-text-heading k-heading">{{ t('settings.diagnostics_title') }}</h3>
      </div>
      <p class="spa-text-small k-muted">{{ t('settings.diagnostics_hint') }}</p>
      <div class="spa-row privacy-wrap">
        <span class="spa-text-body k-muted">{{ t('settings.session_id_label') }}</span>
        <span class="spa-text-body k-mono" data-testid="session-ref">
          {{ privacy.session_ref ?? '—' }}
        </span>
        <q-btn
          outline
          color="primary"
          icon="content_copy"
          :label="t('settings.copy_session_id')"
          :disable="!privacy.session_ref"
          @click="copySessionRef"
        />
      </div>
      <p class="spa-text-small k-muted">{{ t('settings.session_id_hint') }}</p>
      <div class="spa-row privacy-wrap">
        <q-btn
          unelevated
          color="primary"
          icon="bug_report"
          :label="t('bugreport.menu_item')"
          @click="shell.reportOpen = true"
        />
        <q-btn
          v-if="instance.debug"
          outline
          color="negative"
          icon="science"
          :label="t('settings.trigger_test_error')"
          @click="triggerTestError"
        />
      </div>
      <p v-if="instance.debug" class="spa-text-small k-muted">
        {{ t('settings.trigger_test_error_hint') }}
      </p>
    </section>
    <my-reports />
  </div>
  <load-failed v-else-if="failed" @retry="load" />
</template>

<style scoped>
.privacy-panel {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.privacy-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 20px;
  border-radius: 12px;
}
.privacy-wrap {
  flex-wrap: wrap;
}
</style>
