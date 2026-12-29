<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * A report's chart under its title. The chart library loads with the first chart,
 * not with the page. `build` makes the options from the theme's colours (pass them
 * through `themed`); `name` says what the chart shows to a screen reader.
 */
import { defineAsyncComponent } from 'vue';
import type { ChartColours, ChartOption } from '../../components/charts';

withDefaults(
  defineProps<{
    title: string;
    name: string;
    build: (colours: ChartColours) => ChartOption;
    height?: number;
  }>(),
  { height: 320 },
);

const EChart = defineAsyncComponent(() => import('../../components/EChart.vue'));
</script>

<template>
  <q-card flat class="k-surface report-chart">
    <h3 class="k-muted spa-text-small spa-strong report-chart-title">{{ title }}</h3>
    <div class="report-chart-area" :style="{ height: `${height}px` }">
      <e-chart :build="build" :name="name" />
    </div>
  </q-card>
</template>

<style scoped>
.report-chart {
  padding: 20px;
  border-radius: 12px;
}
.report-chart-title {
  margin: 0 0 12px;
  text-transform: uppercase;
  letter-spacing: 0.2em;
}
.report-chart-area {
  width: 100%;
}
</style>
