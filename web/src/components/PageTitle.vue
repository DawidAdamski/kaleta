<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The title over a screen's content, with the screen's main action beside it.
 * `plain` is for the few pages the restyle left alone: small and bold.
 */
defineProps<{ title: string; plain?: boolean }>();
</script>

<template>
  <div class="spa-title-row">
    <h2 class="k-page-title spa-title" :class="{ 'spa-title--plain': plain }">{{ title }}</h2>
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
  font-size: 32px;
  font-weight: 300;
  line-height: 48px;
}
.spa-title--plain {
  font-size: 24px;
  font-weight: 700;
  line-height: 32px;
  letter-spacing: normal;
}
</style>
