<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Auto-merge of payees, its confidence threshold, and the merge scan on demand.
 * There is no scheduler: the scan runs when the button is pressed, with the
 * switch and threshold as the server keeps them.
 */
import { Notify } from 'quasar';
import { computed, ref, watch } from 'vue';
import { api } from '../../api/client';
import { preferenceChoices } from '../../generated/shared';
import { t } from '../../i18n';
import { usePreferences } from './preferences';

const { session, save } = usePreferences();
/** The slider while it is dragged; saved when it is let go. */
const threshold = ref(session.value.payee_automerge_threshold);
watch(
  () => session.value.payee_automerge_threshold,
  (kept) => (threshold.value = kept),
);
const percent = computed(() => `${Math.round(threshold.value * 100)}%`);
const scanning = ref(false);

function saveThreshold(value: number | null): void {
  if (value === null || value === session.value.payee_automerge_threshold) return;
  void save({ payee_automerge_threshold: value });
}

async function scan(): Promise<void> {
  scanning.value = true;
  const { data } = await api.POST('/api/v1/payees/merges/scan');
  scanning.value = false;
  if (data === undefined) return;
  Notify.create({
    type: 'positive',
    message: t('settings.payee_automerge_done', {
      merged: data.merged,
      proposals: data.proposals,
    }),
  });
}
</script>

<template>
  <div class="automerge" data-payee-automerge>
    <div class="spa-text-small k-muted">{{ t('settings.payee_automerge_hint') }}</div>
    <q-toggle
      :model-value="session.payee_automerge_enabled"
      :label="t('settings.payee_automerge_enabled')"
      @update:model-value="(on: boolean) => save({ payee_automerge_enabled: on })"
    />
    <div class="spa-text-body">
      {{ t('settings.payee_automerge_threshold', { value: percent }) }}
    </div>
    <q-slider
      v-model="threshold"
      :min="preferenceChoices.autoMergeThreshold.min"
      :max="preferenceChoices.autoMergeThreshold.max"
      :step="0.01"
      label
      :label-value="percent"
      class="automerge-slider"
      :aria-label="t('settings.payee_automerge_threshold', { value: percent })"
      @change="saveThreshold"
    />
    <div>
      <q-btn
        outline
        no-caps
        color="primary"
        icon="manage_search"
        :label="t('settings.payee_automerge_run')"
        :loading="scanning"
        @click="scan"
      />
    </div>
  </div>
</template>

<style scoped>
.automerge {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 8px;
}
.automerge-slider {
  max-width: 320px;
}
</style>
