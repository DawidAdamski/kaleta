<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** The title over a screen's content, with the screen's main action beside it. */
defineProps<{ title: string; subtitle?: string }>();
</script>

<template>
  <div class="spa-title-row">
    <div>
      <h2 class="k-page-title spa-text-title">{{ title }}</h2>
      <div v-if="subtitle" class="spa-text-body k-muted">{{ subtitle }}</div>
    </div>
    <slot />
  </div>
</template>

<style scoped>
.spa-title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}
.spa-title {
  margin: 0;
}
</style>
