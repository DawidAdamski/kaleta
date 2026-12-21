<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** One card of the page: what it looks for, how much it found, and the groups. */
import { t } from '../../i18n';

defineProps<{
  title: string;
  hint: string;
  /** What to say when nothing was found. */
  empty: string;
  /** How many were found, and how many of them the API gave. */
  total: number;
  shown: number;
}>();
</script>

<template>
  <section class="k-surface housekeeping-section">
    <div class="housekeeping-head">
      <h3 class="spa-text-heading k-heading">{{ title }}</h3>
      <q-badge v-if="total > 0" rounded color="warning">
        {{ t('housekeeping.group_count', { count: total }) }}
      </q-badge>
    </div>
    <div class="spa-text-body k-muted">{{ hint }}</div>
    <div v-if="total === 0" class="housekeeping-empty spa-text-body k-muted">{{ empty }}</div>
    <slot />
    <div v-if="shown < total" class="spa-text-body k-muted">
      {{ t('housekeeping.showing', { shown, count: total }) }}
    </div>
  </section>
</template>

<style scoped>
.housekeeping-section {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 20px;
  border-radius: 12px;
}
.housekeeping-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
}
.housekeeping-empty {
  margin-top: 8px;
}
</style>
