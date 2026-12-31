<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** One card of the Data tab: an icon and a heading, a hint, then what the card holds. */
defineProps<{ icon: string; title: string; hint: string }>();
</script>

<template>
  <q-card class="k-surface k-card-wide data-card">
    <div class="data-card-head">
      <q-icon :name="icon" color="primary" size="20px" />
      <h2 class="k-card-title k-card-title--sm">{{ title }}</h2>
    </div>
    <p class="spa-text-small k-muted">{{ hint }}</p>
    <slot />
  </q-card>
</template>

<style scoped>
.data-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 24px;
}
.data-card :deep(p) {
  margin: 0;
}
.data-card-head {
  display: flex;
  align-items: center;
  gap: 8px;
}
.data-card-head h2 {
  margin: 0;
}
/* A row of the card's buttons. */
.data-card :deep(.data-actions) {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
}
</style>
