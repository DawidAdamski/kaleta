<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** The title over a screen's content, with the screen's main action beside it. */
defineProps<{ title: string }>();
</script>

<template>
  <div class="spa-title-row">
    <h2 class="spa-title">{{ title }}</h2>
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
  font-size: 24px;
  font-weight: 700;
  line-height: 32px;
  letter-spacing: normal;
}
</style>
