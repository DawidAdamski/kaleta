<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** One preference, or a few that belong together: an icon, a title, a hint, the controls. */
defineProps<{ icon: string; title: string; hint?: string }>();
</script>

<template>
  <q-card flat class="k-surface preference-card">
    <div class="preference-head">
      <q-icon :name="icon" color="primary" size="20px" />
      <h3 class="spa-text-heading k-heading">{{ title }}</h3>
    </div>
    <div v-if="hint" class="spa-text-small k-muted">{{ hint }}</div>
    <slot />
  </q-card>
</template>

<style scoped>
.preference-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 20px;
  border-radius: 12px;
}
.preference-head {
  display: flex;
  align-items: center;
  gap: 8px;
}
.preference-head h3 {
  margin: 0;
}
</style>
