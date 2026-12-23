<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * A chart, drawn by ECharts on a canvas: the library the NiceGUI pages draw with
 * (`ui.echart`), so a ported chart keeps its look. Only what is registered in
 * `charts.ts` is bundled.
 *
 * `build` makes the options from the theme's colours, read off the page; it runs
 * again when they change (dark mode) and whenever its own inputs change. The page's
 * policy allows no style attribute in markup, so a tooltip is drawn on the canvas
 * (`renderMode: 'richText'`), never as HTML.
 */
import { onBeforeUnmount, onMounted, shallowRef, watch } from 'vue';
import { echarts, type ChartOption, type ChartColours, themeColours } from './charts';
import { useSessionStore } from '../stores/session';

const props = defineProps<{ build: (colours: ChartColours) => ChartOption; name: string }>();
const host = shallowRef<HTMLDivElement | null>(null);
let chart: echarts.ECharts | null = null;
let observer: ResizeObserver | null = null;
const session = useSessionStore();

function draw(): void {
  if (chart === null || host.value === null) return;
  chart.setOption(props.build(themeColours(host.value)), { notMerge: true });
}

onMounted(() => {
  if (host.value === null) return;
  chart = echarts.init(host.value, null, { renderer: 'canvas' });
  draw();
  observer = new ResizeObserver(() => chart?.resize());
  observer.observe(host.value);
});

watch(() => props.build, draw);
// The class on <body> changes in the same tick; the colours are read after it.
watch(
  () => session.session?.dark_mode,
  () => requestAnimationFrame(draw),
);

onBeforeUnmount(() => {
  observer?.disconnect();
  chart?.dispose();
  chart = null;
});
</script>

<template>
  <div ref="host" class="spa-chart" role="img" :aria-label="name" />
</template>

<style scoped>
.spa-chart {
  width: 100%;
  height: 100%;
}
</style>
