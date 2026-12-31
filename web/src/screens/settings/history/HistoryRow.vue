<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { computed } from 'vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { changesSummary, operationBadge, revertible, timestampText } from './historyText';

const props = defineProps<{
  entry: components['schemas']['AuditEntryResponse'];
  /** A household: the row says who made the change. */
  showWho: boolean;
}>();
defineEmits<{ revert: [] }>();

const badge = computed(() => operationBadge(props.entry.operation));
</script>

<template>
  <q-tr :class="{ 'history-reverted': entry.reverted }">
    <q-td class="text-left history-time">{{ timestampText(entry.timestamp) }}</q-td>
    <q-td class="text-left">
      <q-badge :color="badge.color" :label="badge.label" />
    </q-td>
    <q-td v-if="showWho" class="text-left" :data-testid="`audit-who-${entry.id}`">
      {{ entry.member_name ?? '—' }}
    </q-td>
    <q-td class="text-left">{{ entry.table_name }}</q-td>
    <q-td class="text-right">{{ entry.record_id ?? '—' }}</q-td>
    <q-td class="text-left history-changes">{{ changesSummary(entry) }}</q-td>
    <q-td auto-width class="text-right">
      <q-badge v-if="entry.reverted" color="grey" :label="t('audit.reverted')" />
      <q-btn
        v-else-if="revertible(entry)"
        flat
        dense
        no-caps
        color="warning"
        :label="t('audit.revert')"
        @click="$emit('revert')"
      />
    </q-td>
  </q-tr>
</template>

<style scoped>
.history-reverted {
  opacity: 0.5;
}
.history-time {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.history-changes {
  max-width: 320px;
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
