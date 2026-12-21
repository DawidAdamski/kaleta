<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** What a list shows when there is nothing in it yet, and how to begin. */
defineProps<{ icon: string; title: string; hint: string }>();
</script>

<template>
  <div class="spa-empty spa-text-body k-muted">
    <q-icon :name="icon" size="4rem" />
    <div class="spa-text-heading">{{ title }}</div>
    <div>{{ hint }}</div>
  </div>
</template>

<style scoped>
.spa-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  padding: 80px 0;
}
</style>
