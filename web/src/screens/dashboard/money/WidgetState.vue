<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * What a widget shows until its figures are there: a skeleton while they load, and a
 * line with "Try again" when they did not. Each widget loads on its own, so one that
 * fails or is slow leaves the others as they are.
 */
import { t } from '../../../i18n';

defineProps<{ failed: boolean }>();
defineEmits<{ retry: [] }>();
</script>

<template>
  <div v-if="failed" class="dash-failed" role="alert">
    <span class="spa-text-body k-muted">{{ t('dashboard.widget_failed') }}</span>
    <q-btn
      flat
      dense
      no-caps
      color="primary"
      :label="t('common.try_again')"
      @click="$emit('retry')"
    />
  </div>
  <q-skeleton
    v-else
    class="k-skeleton dash-skeleton"
    type="rect"
    role="status"
    :aria-label="t('dashboard.widget_loading')"
  />
</template>

<style scoped>
.dash-failed {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.dash-skeleton {
  width: 100%;
  min-height: 72px;
  border-radius: 10px;
}
</style>
