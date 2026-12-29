<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Budget against spending for one calendar month: the totals and how many categories
 * went over, plan and spending as bars, and a table with the variance of each
 * (KAL-RPT-302). A category without a budget is never over; spending without a
 * category has a row of its own. Both differ from the Realization tab of Budgets,
 * and the page says so.
 */
import { api } from '../../api/client';
import type { ChartColours, ChartOption } from '../../components/charts';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { countText, moneyText } from '../../money';
import { twoDigits, type CsvFile } from './csv';
import type { ReportColumn, ReportRow } from './parts';
import { monthQuery, type ReportPeriod } from './period';
import { TOOLTIP, VALUE_LABEL, plotted, themed } from './reportChart';
import ReportChart from './ReportChart.vue';
import ReportFigure from './ReportFigure.vue';
import ReportFrame from './ReportFrame.vue';
import ReportRowBox from './ReportRow.vue';
import ReportTable from './ReportTable.vue';

type Report = components['schemas']['BudgetVarianceResponse'];
type Line = components['schemas']['BudgetVarianceRowResponse'];

function load(period: ReportPeriod | null) {
  return api.GET('/api/v1/reports/budget-variance', { params: { query: monthQuery(period) } });
}

function isEmpty(report: Report): boolean {
  return report.rows.length === 0;
}

const ONE_PLACE = new Intl.NumberFormat('en-US', {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

/** `-25.0%`, as the old page wrote it; `—` for a category without a budget. */
function pctText(pct: string | null): string {
  if (pct === null || !/^-?\d+(\.\d+)?$/.test(pct)) return '—';
  return `${ONE_PLACE.format(pct as `${number}`)}%`;
}

function columns(): ReportColumn[] {
  return [
    { key: 'category', label: t('common.category') },
    { key: 'planned', label: t('reports_lib.planned'), figures: true },
    { key: 'actual', label: t('reports_lib.actual'), figures: true },
    { key: 'variance', label: t('reports_lib.variance'), figures: true },
    { key: 'pct', label: '%', figures: true },
  ];
}

/** A row's id: its category, or the spending without one. */
function rowId(line: Line): string {
  return line.category_id === null ? 'none' : String(line.category_id);
}

function rows(report: Report, currency: string): ReportRow[] {
  return report.rows.map((line) => ({
    id: rowId(line),
    cells: {
      category: line.category,
      planned: moneyText(line.planned, currency),
      actual: moneyText(line.actual, currency),
      variance: moneyText(line.variance, currency),
      pct: pctText(line.variance_pct),
    },
  }));
}

/** Variance in red and strong when the API says the row went over its plan. */
function varianceClass(report: Report, row: ReportRow): string {
  const over = report.rows.some((line) => rowId(line) === row.id && line.over_budget);
  return over ? 'k-amount--out spa-strong' : 'k-amount--in';
}

function csv(report: Report): CsvFile {
  return {
    name: `budget_variance_${report.year}_${twoDigits(report.month)}.csv`,
    header: [
      t('common.category'),
      t('reports_lib.planned'),
      t('reports_lib.actual'),
      t('reports_lib.variance'),
      'variance_pct',
    ],
    rows: report.rows.map((line) => [
      line.category,
      line.planned,
      line.actual,
      line.variance,
      pctText(line.variance_pct),
    ]),
  };
}

/** Plan and spending side by side for each category, as the old page drew them. */
function chart(report: Report): (colours: ChartColours) => ChartOption {
  const planned = t('reports_lib.planned');
  const actual = t('reports_lib.actual');
  return (colours) =>
    themed(
      {
        tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, ...TOOLTIP },
        legend: { data: [planned, actual], bottom: 0 },
        grid: { left: '3%', right: '4%', bottom: 48, top: 16, containLabel: true },
        xAxis: {
          type: 'category',
          data: report.rows.map((line) => line.category),
          axisLabel: { rotate: 30, width: 120, overflow: 'truncate', interval: 0 },
        },
        yAxis: { type: 'value', axisLabel: VALUE_LABEL },
        series: [
          {
            name: planned,
            type: 'bar',
            itemStyle: { color: colours.ink },
            data: report.rows.map((line) => plotted(line.planned)),
          },
          {
            name: actual,
            type: 'bar',
            itemStyle: { color: colours.accent },
            data: report.rows.map((line) => plotted(line.actual)),
          },
        ],
      },
      colours,
    );
}
</script>

<template>
  <report-frame
    :title="t('reports_lib.budget_variance')"
    :description="t('reports_lib.budget_variance_desc')"
    :periods="['month']"
    :load="load"
    :is-empty="isEmpty"
    :csv="csv"
  >
    <template #default="{ report, currency }">
      <p class="k-muted spa-text-small variance-note">
        {{ t('reports_lib.budget_variance_note') }}
      </p>
      <report-row-box>
        <report-figure
          :label="t('reports_lib.total_planned')"
          :value="moneyText(report.total_planned, currency)"
          icon="event_note"
          tone="accent"
        />
        <report-figure
          :label="t('reports_lib.total_actual')"
          :value="moneyText(report.total_actual, currency)"
          icon="fact_check"
          tone="warn"
        />
        <report-figure
          :label="t('reports_lib.over_budget_count')"
          :value="countText(report.over_budget_count)"
          icon="warning"
          :tone="report.over_budget_count > 0 ? 'out' : 'neutral'"
        />
      </report-row-box>
      <report-chart
        :title="t('reports_lib.plan_vs_actual')"
        :name="t('reports_lib.plan_vs_actual')"
        :build="chart(report)"
      />
      <report-table
        :title="t('reports_lib.variance')"
        icon="balance"
        :columns="columns()"
        :rows="rows(report, currency)"
      >
        <template #cell-variance="{ row }">
          <span :class="varianceClass(report, row)">{{ row.cells.variance }}</span>
        </template>
      </report-table>
    </template>
  </report-frame>
</template>

<style scoped>
.variance-note {
  margin: 0;
}
</style>
