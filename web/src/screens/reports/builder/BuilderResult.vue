<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The answer of the last run, under the title of the query that ran: an edit not
 * run yet never relabels it. One dimension is ranked rows (artboard `3e`), a table,
 * a line, a pie or a donut; a second dimension is a grid, stacked bars or a line per
 * row. The total is the API's, and there is none for an average.
 */
import { computed, defineAsyncComponent } from 'vue';
import type { ChartColours } from '../../../components/charts';
import { t } from '../../../i18n';
import { builderChartOption } from './builderChart';
import {
  barWidths,
  derivedHeaders,
  derivedTexts,
  dimensionText,
  figureText,
  labelText,
  metricHeader,
  rampColour,
  resultTitle,
  shareText,
  type ChartType,
  type RunAnswer,
} from './builderText';

const props = defineProps<{
  run: RunAnswer | null;
  /** The chart the result is drawn as: the one picked, if the query that ran allows it. */
  chart: ChartType;
  running: boolean;
  /** The query was changed after this run. */
  stale: boolean;
  currency: string;
}>();

const EChart = defineAsyncComponent(() => import('../../../components/EChart.vue'));

const result = computed(() => props.run?.result ?? null);
const active = computed(() => props.run?.options.active_columns ?? []);
const window = computed(() => props.run?.config.window ?? 3);
const headers = computed(() => derivedHeaders(active.value, window.value));
const title = computed(() =>
  props.run === null ? '' : resultTitle(props.run.config, active.value),
);
const total = computed(() => {
  const answer = result.value;
  if (answer === null || answer.rows.length === 0) return null;
  return answer.shape === 'rows' ? answer.total : answer.grand_total;
});
const widths = computed(() =>
  result.value?.shape === 'rows' ? barWidths(result.value.rows.map((row) => row.value)) : [],
);
const pivotColumns = computed(() => {
  const answer = result.value;
  if (answer?.shape !== 'pivot') return '';
  const perSeries = ['minmax(84px,1fr)', ...headers.value.map(() => 'minmax(64px,0.8fr)')];
  const columns = ['minmax(148px,1.6fr)', ...answer.series.flatMap(() => perSeries)];
  if (answer.series_totals !== null) columns.push('minmax(96px,1fr)');
  return columns.join(' ');
});
const chartName = computed(() => title.value);

function build(colours: ChartColours) {
  const answer = result.value;
  if (answer === null) return {};
  return builderChartOption(answer, props.chart, window.value, colours);
}
</script>

<template>
  <div class="builder-result">
    <div v-if="run === null" class="builder-result-empty">
      <q-spinner v-if="running" size="32px" />
      <q-icon v-else name="query_stats" size="35px" class="k-muted" />
      <span class="k-muted spa-text-body">
        {{ running ? t('common.loading') : t('reports.run_to_preview') }}
      </span>
    </div>
    <template v-else-if="result !== null">
      <div class="builder-result-head">
        <span class="k-card-title">{{ title }}</span>
        <span v-if="total !== null" class="k-result-total">
          {{ t('reports.result_total', { amount: `${figureText(total)} ${currency}` }) }}
        </span>
      </div>
      <div v-if="stale || running" class="k-muted spa-text-small builder-result-stale">
        <q-spinner v-if="running" size="14px" />
        {{ running ? t('common.loading') : t('reports.result_stale') }}
      </div>

      <div v-if="result.rows.length === 0" class="k-muted spa-text-body builder-result-none">
        {{ t('reports.no_data') }}
      </div>

      <div v-else-if="result.shape === 'rows' && chart === 'bar'" class="builder-bars">
        <div v-for="(row, rank) in result.rows" :key="rank" class="k-report-bar-row">
          <span class="spa-text-cell k-ink builder-bar-name">{{ labelText(row.label) }}</span>
          <span class="k-report-bar-track">
            <span
              class="k-report-bar-fill"
              :style="{
                width: `${widths[rank] ?? 0}%`,
                background: rampColour(rank, result.rows.length),
              }"
            />
          </span>
          <span class="k-mono spa-text-cell spa-strong k-ink builder-figure">
            {{ figureText(row.value) }}
          </span>
          <span class="k-mono spa-text-small k-muted builder-figure">{{
            shareText(row.share)
          }}</span>
        </div>
      </div>

      <q-markup-table
        v-else-if="result.shape === 'rows' && chart === 'table'"
        flat
        dense
        separator="horizontal"
        class="k-table builder-table"
      >
        <thead>
          <tr>
            <th class="text-left">{{ dimensionText(run.config.dimension) }}</th>
            <th class="text-right">{{ metricHeader(run.config.metric) }}</th>
            <th v-for="header in headers" :key="header" class="text-right">{{ header }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(row, index) in result.rows" :key="index">
            <td class="text-left spa-text-cell">{{ labelText(row.label) }}</td>
            <td class="text-right k-mono spa-text-cell">{{ figureText(row.value) }}</td>
            <td
              v-for="(text, at) in derivedTexts(row, active)"
              :key="at"
              class="text-right k-mono spa-text-cell k-muted"
            >
              {{ text }}
            </td>
          </tr>
        </tbody>
      </q-markup-table>

      <div v-else-if="result.shape === 'pivot' && chart === 'table'" class="builder-pivot-scroll">
        <div class="k-pivot" :style="{ gridTemplateColumns: pivotColumns }">
          <span class="k-pivot-head">{{ dimensionText(run.config.dimension) }}</span>
          <template v-for="(series, index) in result.series" :key="`h${index}`">
            <span class="k-pivot-head k-pivot-figure">{{ labelText(series) }}</span>
            <span
              v-for="header in headers"
              :key="header"
              class="k-pivot-head k-pivot-figure k-pivot-derived"
            >
              {{ header }}
            </span>
          </template>
          <span v-if="result.series_totals !== null" class="k-pivot-head k-pivot-figure">
            {{ t('reports.pivot_total') }}
          </span>

          <template v-for="(row, rowIndex) in result.rows" :key="`r${rowIndex}`">
            <span class="k-pivot-cell k-ink">{{ labelText(row.label) }}</span>
            <template v-for="(cell, cellIndex) in row.cells" :key="cellIndex">
              <span class="k-pivot-cell k-pivot-figure">{{ figureText(cell.value) }}</span>
              <span
                v-for="(text, at) in derivedTexts(cell, active)"
                :key="at"
                class="k-pivot-cell k-pivot-figure k-pivot-derived k-muted"
              >
                {{ text }}
              </span>
            </template>
            <span v-if="row.total !== null" class="k-pivot-cell k-pivot-figure k-pivot-total">
              {{ figureText(row.total) }}
            </span>
          </template>

          <template v-if="result.series_totals !== null">
            <span class="k-pivot-cell k-pivot-foot">{{ t('reports.pivot_total') }}</span>
            <template v-for="(sum, index) in result.series_totals" :key="`f${index}`">
              <span class="k-pivot-cell k-pivot-figure k-pivot-foot">{{ figureText(sum) }}</span>
              <!-- A derived figure of a column total is not asked for: empty cells keep the grid. -->
              <span v-for="header in headers" :key="header" class="k-pivot-cell k-pivot-foot" />
            </template>
            <span
              v-if="result.grand_total !== null"
              class="k-pivot-cell k-pivot-figure k-pivot-foot k-pivot-total"
            >
              {{ figureText(result.grand_total) }}
            </span>
          </template>
        </div>
      </div>

      <div v-else class="builder-chart">
        <e-chart :build="build" :name="chartName" />
      </div>
    </template>
  </div>
</template>

<style scoped>
.builder-result-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  height: 320px;
}
.builder-result-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 20px;
}
.builder-result-stale {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: -12px 0 16px;
}
.builder-result-none {
  padding: 48px 0;
  text-align: center;
}
.builder-bars {
  display: flex;
  flex-direction: column;
  gap: 13px;
}
.builder-bar-name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.builder-figure {
  text-align: right;
  white-space: nowrap;
}
.builder-table {
  background: transparent;
  overflow-x: auto;
}
.builder-pivot-scroll {
  width: 100%;
  overflow-x: auto;
}
.builder-chart {
  width: 100%;
  height: 380px;
}
@media (max-width: 767.98px) {
  .k-report-bar-row {
    grid-template-columns: minmax(0, 1fr) 48px auto 36px;
    gap: 10px;
  }
}
</style>
