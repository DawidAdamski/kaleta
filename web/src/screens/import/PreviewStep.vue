<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Step 5: the first rows as the file says them, and how many of each kind it holds. */
import { computed } from 'vue';
import { t, type MessageKey } from '../../i18n';
import { signedFiguresText } from '../../money';
import type { QueuedFile } from './queue';

const props = defineProps<{ file: QueuedFile; maxRows: number | null }>();

/** The import takes at most `maxRows` rows (GET /imports/profiles); say so before it refuses. */
const tooMany = computed(() => {
  const rows = props.file.parse?.row_count ?? 0;
  if (props.maxRows === null || rows <= props.maxRows) return '';
  return t('import.too_many_rows', { count: rows, limit: props.maxRows });
});

const counts = computed(() => props.file.parse?.counts ?? { expense: 0, income: 0, transfer: 0 });
const rows = computed(() => props.file.parse?.preview ?? []);

const TONE: Readonly<Record<string, string>> = {
  income: 'k-amount k-amount--in',
  expense: 'k-amount k-amount--out',
  transfer: 'k-amount k-amount--neutral',
};
</script>

<template>
  <q-card flat class="k-surface import-card">
    <div class="k-card-title">{{ t('import.preview_section') }}</div>
    <div class="spa-text-body k-muted import-preview__hint">{{ t('import.preview_hint') }}</div>
    <div v-if="tooMany" class="k-warning-strip import-preview__strip" role="alert">
      <q-icon name="info" size="17px" />
      <span class="spa-text-small">{{ tooMany }}</span>
    </div>
    <div class="import-preview__stats">
      <span class="k-stat-chip k-stat-chip--expense spa-text-small"
        >{{ t('import.stats_expense') }}: {{ counts.expense }}</span
      >
      <span class="k-stat-chip k-stat-chip--income spa-text-small"
        >{{ t('import.stats_income') }}: {{ counts.income }}</span
      >
      <span class="k-stat-chip k-stat-chip--transfer spa-text-small"
        >{{ t('import.stats_transfer') }}: {{ counts.transfer }}</span
      >
    </div>
    <q-markup-table flat dense class="k-table">
      <thead>
        <tr>
          <th class="text-left">{{ t('common.date') }}</th>
          <th class="text-right">{{ t('common.amount') }}</th>
          <th class="text-left">{{ t('common.description') }}</th>
          <th class="text-left">{{ t('common.type') }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="rows.length === 0">
          <td colspan="4" class="k-muted">{{ t('import.preview_hint') }}</td>
        </tr>
        <tr v-for="row in rows" :key="row.row_index">
          <td class="k-mono">{{ row.date }}</td>
          <td class="text-right">
            <span :class="TONE[row.kind]">{{ signedFiguresText(row.amount) }}</span>
          </td>
          <td>{{ row.description }}</td>
          <td>{{ t(`common.${row.kind}` as MessageKey) }}</td>
        </tr>
      </tbody>
    </q-markup-table>
    <slot />
  </q-card>
</template>

<style scoped>
.import-card {
  border-radius: 12px;
  padding: 22px 24px;
}
.import-preview__hint {
  margin-bottom: 8px;
}
.import-preview__strip {
  display: flex;
  align-items: center;
  gap: 9px;
  margin-bottom: 12px;
  padding: 11px 14px;
  border-radius: 8px;
}
.import-preview__stats {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 12px;
}
</style>
