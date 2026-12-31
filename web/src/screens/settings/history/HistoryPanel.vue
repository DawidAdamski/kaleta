<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Settings → History: the family's newest changes, each one revertible, and clearing them. */
import { Notify, type QTableColumn } from 'quasar';
import { computed, ref } from 'vue';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import ConfirmDialog from '../../../components/ConfirmDialog.vue';
import DataTable from '../../../components/DataTable.vue';
import LoadFailed from '../../../components/LoadFailed.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import HistoryRow from './HistoryRow.vue';

type Entry = components['schemas']['AuditEntryResponse'];

const { value: history, failed, reload } = useAnswer(() => api.GET('/api/v1/audit'));
const clearOpen = ref(false);

const columns = computed<QTableColumn<Entry>[]>(() => [
  { name: 'timestamp', label: t('audit.timestamp'), field: 'timestamp', align: 'left' },
  { name: 'operation', label: t('audit.operation'), field: 'operation', align: 'left' },
  ...(history.value?.household
    ? [{ name: 'who', label: t('audit.who'), field: 'member_name', align: 'left' } as const]
    : []),
  { name: 'table', label: t('audit.table'), field: 'table_name', align: 'left' },
  { name: 'record', label: t('audit.record_id'), field: 'record_id', align: 'right' },
  {
    name: 'changes',
    label: t('audit.changes'),
    field: 'changed_fields',
    align: 'left',
    sortable: false,
  },
  { name: 'actions', label: '', field: 'id', align: 'right', sortable: false },
]);

async function revert(entry: Entry): Promise<void> {
  const { response } = await api.POST('/api/v1/audit/{audit_id}/revert', {
    params: { path: { audit_id: entry.id } },
  });
  if (response.ok) Notify.create({ type: 'positive', message: t('audit.reverted_ok') });
  // Also after a refusal: the entry may have been reverted or cleared meanwhile.
  await reload();
}

async function clearHistory(): Promise<void> {
  const { response } = await api.DELETE('/api/v1/audit');
  if (response.ok) Notify.create({ type: 'positive', message: t('audit.cleared') });
  await reload();
}
</script>

<template>
  <section class="k-surface settings-card" data-settings-panel="history">
    <div class="history-head">
      <h3 class="spa-text-heading k-heading">{{ t('audit.title') }}</h3>
      <q-btn
        flat
        dense
        no-caps
        color="negative"
        icon="delete_sweep"
        :label="t('audit.clear')"
        @click="clearOpen = true"
      />
    </div>
    <div class="spa-text-small k-muted">
      {{ t('audit.hint', { n: history?.max_entries ?? 100 }) }}
    </div>
    <data-table
      v-if="history !== null && history.entries.length > 0"
      :rows="history.entries"
      :columns="columns"
    >
      <template #row="{ row }">
        <history-row :entry="row" :show-who="history.household" @revert="revert(row)" />
      </template>
    </data-table>
    <div v-else-if="history !== null" class="spa-text-body k-muted">{{ t('audit.empty') }}</div>
    <load-failed v-else-if="failed" @retry="reload" />
  </section>
  <confirm-dialog
    v-model="clearOpen"
    :question="t('audit.clear_confirm')"
    :action="{ label: t('audit.clear'), icon: 'delete_sweep' }"
    @confirm="clearHistory"
  />
</template>

<style scoped>
.settings-card {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 20px;
  border-radius: 12px;
}
.history-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
</style>
