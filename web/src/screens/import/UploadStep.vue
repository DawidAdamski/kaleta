<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Step 2: the drop zone, what the active statement says about itself, and the queue
 * with its batch account. The file input itself is the screen's, so that a file can
 * be dropped in from any step.
 */
import { computed } from 'vue';
import { t, translated } from '../../i18n';
import type { AccountOption } from './options';
import QueueRow from './QueueRow.vue';
import type { QueuedFile } from './queue';

const props = defineProps<{
  files: readonly QueuedFile[];
  active: QueuedFile | null;
  profile: string;
  accounts: readonly AccountOption[];
  bulkAccountId: number | null;
  importing: boolean;
}>();
const emit = defineEmits<{
  pick: [];
  drop: [files: File[]];
  select: [id: string];
  remove: [id: string];
  again: [id: string];
  bulk: [accountId: number | null];
}>();

const hint = computed(
  () => translated(`import.upload_hint_${props.profile}`) ?? t('import.upload_hint_generic'),
);
const dropHint = computed(
  () => translated(`import.drop_hint_${props.profile}`) ?? t('import.drop_hint_generic'),
);
const metadata = computed(() => props.active?.parse?.metadata ?? null);
const accountLabels = computed(() => new Map(props.accounts.map((a) => [a.value, a.label])));

function dropped(event: DragEvent): void {
  const files = [...(event.dataTransfer?.files ?? [])];
  if (files.length > 0) emit('drop', files);
}
</script>

<template>
  <q-card flat class="k-surface import-card">
    <div class="k-card-title">{{ t('import.upload_section') }}</div>
    <div class="spa-text-body k-muted import-upload__hint">{{ hint }}</div>
    <div class="import-upload__zone" @dragover.prevent @drop.prevent="dropped">
      <q-btn
        outline
        no-caps
        color="primary"
        icon="upload_file"
        class="spa-text-cell"
        :label="t('import.choose_file')"
        @click="$emit('pick')"
      />
      <span class="spa-text-small k-muted">{{ dropHint }}</span>
    </div>
  </q-card>
  <q-card v-if="metadata" flat class="k-info-banner import-card import-meta">
    <span class="k-eyebrow k-ink-2">{{ t('import.detected_client') }}</span>
    <span class="spa-text-body">{{ metadata.client_name }}</span>
    <span class="k-eyebrow k-ink-2">{{ t('import.detected_account_type') }}</span>
    <span class="spa-text-body">{{ metadata.account_type }}</span>
    <span class="k-eyebrow k-ink-2">{{ t('import.detected_currency') }}</span>
    <span class="spa-text-body">{{ metadata.currency }}</span>
    <span class="k-eyebrow k-ink-2">{{ t('import.detected_account') }}</span>
    <span class="spa-text-body">{{ metadata.account_number }}</span>
    <span class="k-eyebrow k-ink-2">{{ t('import.detected_period') }}</span>
    <span class="spa-text-body">{{
      metadata.date_from && metadata.date_to ? `${metadata.date_from} – ${metadata.date_to}` : '—'
    }}</span>
    <span class="k-eyebrow k-ink-2">{{ t('import.detected_tx_count') }}</span>
    <span class="spa-text-body">{{ active?.parse?.row_count ?? 0 }}</span>
  </q-card>
  <q-card flat class="k-surface import-card">
    <div class="k-card-title">{{ t('import.queue_section') }}</div>
    <div class="spa-text-body k-muted">{{ t('import.queue_active_hint') }}</div>
    <div class="import-queue__bulk">
      <q-select
        :model-value="bulkAccountId"
        :options="accounts"
        :label="t('import.bulk_account')"
        emit-value
        map-options
        clearable
        class="import-queue__bulk-select"
        @update:model-value="(value: number | null) => $emit('bulk', value ?? null)"
      />
      <span class="spa-text-body k-muted">{{ t('import.bulk_account_hint') }}</span>
    </div>
    <div v-if="files.length === 0" class="spa-text-body k-muted import-queue__empty">
      {{ t('import.queue_empty') }}
    </div>
    <queue-row
      v-for="file in files"
      :key="file.id"
      :file="file"
      :active="file.id === active?.id"
      :account-label="file.accountId === null ? null : (accountLabels.get(file.accountId) ?? null)"
      :importing="importing"
      @select="$emit('select', file.id)"
      @remove="$emit('remove', file.id)"
      @again="$emit('again', file.id)"
    />
  </q-card>
  <slot />
</template>

<style scoped>
.import-card {
  border-radius: 12px;
  padding: 22px 24px;
}
.import-upload__hint {
  margin-bottom: 12px;
}
.import-upload__zone {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 28px 16px;
  border: 1px dashed var(--k-border-strong);
  border-radius: 12px;
  background: var(--k-surface);
}
.import-meta {
  display: grid;
  grid-template-columns: max-content 1fr;
  align-items: baseline;
  gap: 4px 24px;
}
.import-queue__bulk {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 12px;
  margin: 8px 0 12px;
}
.import-queue__bulk-select {
  flex: 1;
  min-width: 16rem;
}
.import-queue__empty {
  padding: 8px 0;
}
</style>
