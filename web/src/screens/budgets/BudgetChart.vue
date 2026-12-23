<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Budget against actual, a pair of bars per category (ECharts, as the old page drew it).
 *
 * The colours are the theme's own: read from its custom properties when the chart is
 * drawn, and again when the mode changes. The tooltip is drawn on the canvas, since the
 * page's policy refuses the inline styles of an HTML one.
 */
import { BarChart } from 'echarts/charts';
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components';
import { init, use, type ECharts } from 'echarts/core';
import { CanvasRenderer } from 'echarts/renderers';
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { useSessionStore } from '../../stores/session';

use([BarChart, GridComponent, LegendComponent, TooltipComponent, CanvasRenderer]);

type Row = components['schemas']['BudgetSummaryRow'];

const props = defineProps<{ rows: readonly Row[] }>();
const session = useSessionStore();
const host = ref<HTMLElement | null>(null);
/** 48px a category, and never less than 300px. */
const height = computed(() => `${Math.max(300, props.rows.length * 48)}px`);
let chart: ECharts | null = null;

function color(name: string): string {
  return getComputedStyle(document.body).getPropertyValue(name).trim();
}

/** The figure a bar is as long as: plotted, never added up. */
function length(amount: string): number {
  return Number(amount);
}

function options() {
  const text = color('--k-muted');
  const rule = color('--k-border');
  const budgeted = t('budgets.budgeted');
  const actual = t('budgets.actual');
  return {
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, renderMode: 'richText' },
    legend: { data: [budgeted, actual], bottom: 0, textStyle: { color: text } },
    grid: { left: '3%', right: '4%', bottom: '12%', containLabel: true },
    xAxis: {
      type: 'value',
      axisLabel: { formatter: '{value} zł', color: text },
      axisLine: { lineStyle: { color: rule } },
      splitLine: { lineStyle: { color: rule } },
    },
    yAxis: {
      type: 'category',
      data: props.rows.map((row) => row.category_name),
      inverse: true,
      axisLabel: { color: text },
      axisLine: { lineStyle: { color: rule } },
      splitLine: { lineStyle: { color: rule } },
    },
    series: [
      {
        name: budgeted,
        type: 'bar',
        data: props.rows.map((row) => length(row.budget_amount)),
        itemStyle: { color: color('--k-neutral-bar') },
        barGap: '0%',
      },
      {
        name: actual,
        type: 'bar',
        // The legend's key; each bar has its own colour, over or within its budget.
        itemStyle: { color: color('--k-ink') },
        data: props.rows.map((row) => ({
          value: length(row.actual_amount),
          itemStyle: { color: color(row.over_budget ? '--k-expense' : '--k-income') },
        })),
      },
    ],
  };
}

function draw(): void {
  if (host.value === null) return;
  chart ??= init(host.value);
  chart.setOption(options(), true);
  chart.resize();
}

const resized = new ResizeObserver(() => chart?.resize());
onMounted(() => {
  draw();
  if (host.value !== null) resized.observe(host.value);
});
onBeforeUnmount(() => {
  resized.disconnect();
  chart?.dispose();
  chart = null;
});
watch(
  () => [props.rows, session.session?.dark_mode],
  // The mode's class is on the body before its colours can be read.
  () => requestAnimationFrame(draw),
);
</script>

<template>
  <div
    ref="host"
    class="budget-chart"
    :style="{ height }"
    role="img"
    :aria-label="t('budgets.vs_actual')"
  />
</template>

<style scoped>
.budget-chart {
  width: 100%;
}
</style>
