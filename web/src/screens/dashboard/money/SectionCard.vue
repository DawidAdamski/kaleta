<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * A widget's card with its title and subtitle over what it shows, as
 * `dashboard_widgets.helpers.section_card` drew it. Until the figures are there, it
 * shows the widget's loading or error state in their place.
 */
import WidgetState from './WidgetState.vue';

defineProps<{ title: string; subtitle: string; ready: boolean; failed: boolean }>();
defineEmits<{ retry: [] }>();
</script>

<template>
  <!-- The subtitle 4px under the title and the content 14px under it, as the activity
       cards and artboard `1c` set them. -->
  <q-card class="k-surface k-dash-card dash-card dash-card--flush">
    <div class="k-card-title">{{ title }}</div>
    <div class="k-card-subtitle dash-card__subtitle">{{ subtitle }}</div>
    <div v-if="ready" class="section-body">
      <slot />
    </div>
    <widget-state v-else :failed="failed" @retry="$emit('retry')" />
  </q-card>
</template>

<style scoped src="./money.css"></style>
<style scoped>
.section-body {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 16px;
  min-height: 0;
}
</style>
