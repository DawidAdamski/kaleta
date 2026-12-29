<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * One widget, on the grid or in a band. It loads its own component and its own
 * data; one that breaks shows that it did, and the others carry on.
 */
import { defineAsyncComponent, onErrorCaptured, ref, type Component } from 'vue';
import { t } from '../../i18n';
import { widgets, type WidgetId } from './widgets';

const props = defineProps<{ id: WidgetId; cols: number; rows: number; title: string }>();

const cache = new Map<WidgetId, Component>();

function component(id: WidgetId): Component | null {
  const load = widgets[id];
  if (load === undefined) return null;
  let found = cache.get(id);
  if (found === undefined) {
    found = defineAsyncComponent(load);
    cache.set(id, found);
  }
  return found;
}

const failed = ref(false);
const attempt = ref(0);
const drawn = component(props.id);

onErrorCaptured((error) => {
  console.error(`[dashboard] ${props.id}`, error);
  failed.value = true;
  return false;
});

function retry(): void {
  failed.value = false;
  attempt.value += 1;
}
</script>

<template>
  <div v-if="failed" class="k-surface k-dash-card cell-note" role="alert">
    <div class="k-card-title">{{ title }}</div>
    <div class="spa-text-body k-muted">{{ t('common.load_failed') }}</div>
    <q-btn flat no-caps color="primary" :label="t('common.try_again')" @click="retry" />
  </div>
  <component :is="drawn" v-else-if="drawn !== null" :key="attempt" :cols="cols" :rows="rows" />
  <div v-else class="k-surface k-dash-card cell-note">
    <div class="k-card-title">{{ title }}</div>
  </div>
</template>

<style scoped>
.cell-note {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
}
</style>
