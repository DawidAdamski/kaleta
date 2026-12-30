<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * One file of the queue: its name (the keyboard's way to choose it), what happened to
 * it, the rule and the account it goes to, its status and its removal.
 */
import { computed } from 'vue';
import IconButton from '../../components/IconButton.vue';
import { t, type MessageKey } from '../../i18n';
import type { QueuedFile } from './queue';

const props = defineProps<{
  file: QueuedFile;
  active: boolean;
  accountLabel: string | null;
  importing: boolean;
}>();
defineEmits<{ select: []; remove: []; again: [] }>();

const ICONS: Readonly<Record<string, string>> = {
  done: 'check_circle',
  failed: 'error',
  importing: 'hourglass_empty',
};
const COLOURS: Readonly<Record<string, string>> = {
  pending: 'grey-6',
  needs_mapping: 'amber-8',
  ready: 'primary',
  importing: 'amber-7',
  done: 'positive',
  failed: 'negative',
};

const colour = computed(() => COLOURS[props.file.status] ?? 'grey-6');

const subtitle = computed(() => {
  const file = props.file;
  if (file.status === 'done') {
    const parts = [t('import.done', { count: file.imported })];
    if (file.skipped.length > 0) {
      parts.push(t('import.skipped_dupes', { count: file.skipped.length }));
    }
    return parts.join(' · ');
  }
  if (file.status === 'failed') return file.statusMsg || t('import.queue_status_failed');
  if (file.status === 'needs_mapping') return file.statusMsg || t('import.mapping_required');
  if (file.parse !== null && file.parse.row_count > 0) {
    return t('import.rows_loaded', { count: file.parse.row_count });
  }
  return file.statusMsg;
});
</script>

<template>
  <div
    class="import-queue-row cursor-pointer"
    :class="active ? 'border-primary' : 'border-transparent'"
    :data-queue-row="file.filename"
    @click="$emit('select')"
  >
    <q-icon
      :name="ICONS[file.status] ?? 'description'"
      size="1.2rem"
      :color="colour"
      class="import-queue-row__icon"
    />
    <div class="import-queue-row__main">
      <button
        type="button"
        class="k-plain-button import-queue-row__name spa-text-body spa-strong"
        :data-queue-name="file.id"
        @click.stop="$emit('select')"
      >
        {{ file.filename }}
      </button>
      <div v-if="subtitle" class="spa-text-small k-muted">{{ subtitle }}</div>
      <div class="import-queue-row__chips">
        <q-chip v-if="file.rulePattern" dense outline color="primary" class="spa-text-small">
          {{ t('import.rule_chip', { pattern: file.rulePattern }) }}
        </q-chip>
        <q-chip v-if="accountLabel" dense outline color="grey-7" class="spa-text-small">
          {{ accountLabel }}
        </q-chip>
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
          @click.stop="$emit('again')"
        />
      </div>
    </div>
    <q-chip dense outline :color="colour" class="spa-text-small">
      {{ t(`import.queue_status_${file.status}` as MessageKey) }}
    </q-chip>
    <icon-button
      icon="close"
      :name="t('import.queue_remove')"
      color="grey-7"
      :disable="file.status === 'importing'"
      @click.stop="$emit('remove')"
    />
  </div>
</template>

<style scoped>
.import-queue-row {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 8px;
  border-radius: 4px;
  border-left: 4px solid transparent;
}
.import-queue-row.border-primary {
  border-left-color: var(--k-accent);
}
.import-queue-row__icon {
  margin-top: 4px;
}
.import-queue-row__main {
  display: flex;
  flex-direction: column;
  gap: 4px;
  flex: 1;
  min-width: 0;
}
.import-queue-row__name {
  text-align: left;
  overflow-wrap: anywhere;
}
.import-queue-row__chips {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
</style>
