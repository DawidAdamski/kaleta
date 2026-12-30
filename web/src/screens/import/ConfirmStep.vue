<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Step 6: what the run did, file by file, and the transfers it may have made. */
import { computed } from 'vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import type { QueuedFile } from './queue';
import TransferReview from './TransferReview.vue';

const props = defineProps<{
  files: readonly QueuedFile[];
  finished: boolean;
  window: components['schemas']['TransferWindow'] | null;
  pairingDays: number;
  tolerance: string;
  importing: boolean;
}>();
defineEmits<{ startNew: []; again: [id: string] }>();

const totals = computed(() => ({
  imported: props.files.reduce((sum, f) => sum + (f.status === 'done' ? f.imported : 0), 0),
  skipped: props.files.reduce((sum, f) => sum + (f.status === 'done' ? f.skipped.length : 0), 0),
  failed: props.files.filter((f) => f.status === 'failed').length,
}));
</script>

<template>
  <q-card v-if="finished" flat class="k-surface import-card">
    <div class="k-card-title import-summary__title">{{ t('import.summary_heading') }}</div>
    <template v-for="file in files" :key="file.id">
      <template v-if="file.status === 'done'">
        <div class="spa-text-body">
          {{
            t('import.summary_row', {
              filename: file.filename,
              imported: file.imported,
              skipped: file.skipped.length,
            })
          }}
        </div>
        <q-expansion-item
          v-if="file.skipped.length > 0"
          dense
          icon="content_copy"
          class="spa-text-body"
          :label="t('import.skipped_list_heading', { count: file.skipped.length })"
        >
          <div
            v-for="row in file.skipped"
            :key="row.row_index"
            class="spa-text-small k-muted import-summary__skipped"
          >
            {{
              t('import.skipped_list_row', {
                date: row.date,
                amount: row.amount,
                description: row.description || '—',
              })
            }}
          </div>
        </q-expansion-item>
      </template>
      <div v-else-if="file.status === 'failed'" class="import-summary__failed">
        <span class="spa-text-body text-negative">
          {{
            t('import.summary_row_failed', {
              filename: file.filename,
              error: file.statusMsg || t('import.queue_status_failed'),
            })
          }}
        </span>
        <q-btn
          v-if="file.reimport"
          flat
          dense
          no-caps
          color="primary"
          icon="replay"
          class="spa-text-small"
          :label="t('import.import_again')"
          :disable="importing"
          @click="$emit('again', file.id)"
        />
      </div>
    </template>
    <div class="spa-text-body spa-strong import-summary__totals">
      {{ t('import.summary_totals', totals) }}
    </div>
    <div class="import-summary__actions">
      <q-btn
        unelevated
        no-caps
        color="primary"
        icon="refresh"
        class="spa-text-cell"
        :label="t('import.start_new')"
        @click="$emit('startNew')"
      />
    </div>
  </q-card>
  <transfer-review
    v-if="finished && window !== null"
    :window="window"
    :pairing-days="pairingDays"
    :tolerance="tolerance"
  />
  <slot />
</template>

<style scoped>
.import-card {
  border-radius: 12px;
  padding: 22px 24px;
}
.import-summary__title {
  margin-bottom: 8px;
}
.import-summary__failed {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.import-summary__skipped {
  padding-left: 16px;
}
.import-summary__totals {
  margin-top: 8px;
}
.import-summary__actions {
  margin-top: 12px;
}
</style>
