<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The paper card of an activity widget: its title, the line under it, and what it
 * holds. Until the first answer it shows a placeholder; when that answer fails, a
 * line that says so and offers to ask again, in place of the content. The `action`
 * slot sits on the title's line.
 */
import { t } from '../../../i18n';

defineProps<{ title: string; subtitle?: string; loading: boolean; failed: boolean }>();
defineEmits<{ retry: [] }>();
</script>

<template>
  <q-card flat class="k-surface k-dash-card activity-card">
    <div class="activity-head">
      <div class="k-card-title">{{ title }}</div>
      <slot name="action" />
    </div>
    <div v-if="subtitle" class="k-card-subtitle activity-subtitle">{{ subtitle }}</div>
    <div v-else class="activity-gap" />
    <div v-if="failed" class="activity-failed spa-text-body k-muted" role="alert">
      <span>{{ t('common.load_failed') }}</span>
      <q-btn
        flat
        dense
        no-caps
        color="primary"
        :label="t('common.try_again')"
        @click="$emit('retry')"
      />
    </div>
    <div v-else-if="loading" class="activity-loading" aria-hidden="true">
      <q-skeleton type="text" width="80%" />
      <q-skeleton type="text" width="60%" />
      <q-skeleton type="text" width="70%" />
    </div>
    <slot v-else />
  </q-card>
</template>

<style scoped>
.activity-card {
  display: flex;
  flex-direction: column;
  /* Every offset is a margin, as artboard `1c` sets them: the line 4px under the
     title, the content 14px under the line, or 16px under a title alone. */
  gap: 0;
  width: 100%;
  height: 100%;
}
.activity-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
}
.activity-subtitle {
  margin-top: 4px;
  margin-bottom: 14px;
}
.activity-gap {
  height: 16px;
}
.activity-failed {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.activity-loading {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
</style>
