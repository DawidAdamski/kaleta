<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Budget against actual, a pair of bars per category (ECharts, as the old page drew it),
 * drawn by the SPA's one chart component with the theme's colours.
 */
import { computed } from 'vue';
import EChart from '../../components/EChart.vue';
import type { ChartColours, ChartOption } from '../../components/charts';
import type { components } from '../../generated/api';
import { t } from '../../i18n';

type Row = components['schemas']['BudgetSummaryRow'];

const props = defineProps<{ rows: readonly Row[] }>();
/** 48px a category, and never less than 300px. */
const height = computed(() => `${Math.max(300, props.rows.length * 48)}px`);

/** The figure a bar is as long as: plotted, never added up. */
function length(amount: string): number {
  return Number(amount);
}

const build = computed(() => (colours: ChartColours): ChartOption => {
  const budgeted = t('budgets.budgeted');
  const actual = t('budgets.actual');
  return {
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, renderMode: 'richText' },
    legend: { data: [budgeted, actual], bottom: 0, textStyle: { color: colours.muted } },
    grid: { left: '3%', right: '4%', bottom: '12%', containLabel: true },
    xAxis: {
      type: 'value',
      axisLabel: { formatter: '{value} zł', color: colours.muted },
      axisLine: { lineStyle: { color: colours.border } },
      splitLine: { lineStyle: { color: colours.border } },
    },
    yAxis: {
      type: 'category',
      data: props.rows.map((row) => row.category_name),
      inverse: true,
      axisLabel: { color: colours.muted },
      axisLine: { lineStyle: { color: colours.border } },
      splitLine: { lineStyle: { color: colours.border } },
    },
    series: [
      {
        name: budgeted,
        type: 'bar',
        data: props.rows.map((row) => length(row.budget_amount)),
        itemStyle: { color: colours.neutralBar },
        barGap: '0%',
      },
      {
        name: actual,
        type: 'bar',
        // The legend's key; each bar has its own colour, over or within its budget.
        itemStyle: { color: colours.ink },
        data: props.rows.map((row) => ({
          value: length(row.actual_amount),
          itemStyle: { color: row.over_budget ? colours.expense : colours.income },
        })),
      },
    ],
  };
});
</script>

<template>
  <div class="budget-chart" :style="{ height }">
    <EChart :build="build" :name="t('budgets.vs_actual')" />
  </div>
</template>

<style scoped>
.budget-chart {
  width: 100%;
}
</style>
