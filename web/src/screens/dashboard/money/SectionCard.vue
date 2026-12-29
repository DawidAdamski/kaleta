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
  <q-card class="k-surface k-dash-card dash-card">
    <div class="k-card-title">{{ title }}</div>
    <div class="k-card-subtitle dash-card__subtitle">{{ subtitle }}</div>
    <slot v-if="ready" />
    <widget-state v-else :failed="failed" @retry="$emit('retry')" />
  </q-card>
</template>

<style scoped src="./money.css"></style>
