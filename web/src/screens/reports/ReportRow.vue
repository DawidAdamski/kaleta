<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * A row of a report's figures, or of its tables (`wide`), side by side while they fit
 * and one under another on a phone.
 */
defineProps<{ wide?: boolean }>();
</script>

<template>
  <div class="report-row" :class="{ 'report-row--wide': wide }">
    <slot />
  </div>
</template>

<style scoped>
.report-row {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  gap: 12px;
}
.report-row > :deep(*) {
  flex: 1 1 176px;
  min-width: 176px;
}
.report-row--wide > :deep(*) {
  flex-basis: 288px;
  min-width: min(288px, 100%);
}
</style>
