<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The savings rate of the last 6, 12 or 24 months: the latest and the average rate,
 * the rate as a line with the target drawn across it, and a table of each month.
 * The API says which months met the target, which one is not over yet, and how the
 * average counts a month without income (as 0%); the page says the last two.
 */
import { computed, ref } from 'vue';
import { api } from '../../api/client';
import type { ChartColours, ChartOption } from '../../components/charts';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { moneyText } from '../../money';
import type { CsvFile } from './csv';
import type { ReportColumn, ReportRow } from './parts';
import { monthCode, rateCell, rateText, shortMonth } from './rates';
import { plotted, themed } from './reportChart';
import ReportChart from './ReportChart.vue';
import ReportFigure from './ReportFigure.vue';
import ReportFrame from './ReportFrame.vue';
import ReportRowBox from './ReportRow.vue';
import ReportTable from './ReportTable.vue';

type Rates = components['schemas']['SavingsRateResponse'];
type Month = components['schemas']['SavingsRateMonthResponse'];

const months = ref(12);
const monthOptions = [6, 12, 24].map((value) => ({ value, label: String(value) }));

const load = computed(() => {
  const count = months.value;
  return () => api.GET('/api/v1/reports/savings-rate', { params: { query: { months: count } } });
});

function latest(rates: Rates): Month | undefined {
  return rates.months[rates.months.length - 1];
}

function columns(): ReportColumn[] {
  return [
    { key: 'month', label: t('common.month') },
    { key: 'income', label: t('common.income'), figures: true },
    { key: 'expenses', label: t('common.expense'), figures: true },
    { key: 'savings', label: t('reports_lib.savings'), figures: true },
    { key: 'rate', label: t('reports_lib.savings_rate'), figures: true },
  ];
}

function rows(rates: Rates, currency: string): ReportRow[] {
  return rates.months.map((month) => ({
    id: monthCode(month.year, month.month),
    cells: {
      month: `${shortMonth(month.month)} ${month.year}`,
      income: moneyText(month.income, currency),
      expenses: moneyText(month.expenses, currency),
      savings: moneyText(month.savings, currency),
      rate: rateText(month.rate_pct),
    },
  }));
}

function csv(rates: Rates): CsvFile {
  return {
    name: 'savings_rate.csv',
    header: [
      t('common.month'),
      t('common.income'),
      t('common.expense'),
      t('reports_lib.savings'),
      t('reports_lib.savings_rate'),
    ],
    rows: rates.months.map((month) => [
      monthCode(month.year, month.month),
      month.income,
      month.expenses,
      month.savings,
      rateCell(month.rate_pct),
    ]),
  };
}

/** The rate as a line, a gap where a month had no income, and the target dashed across. */
function chart(rates: Rates): (colours: ChartColours) => ChartOption {
  const name = t('reports_lib.savings_rate');
  const target = plotted(rates.target_pct);
  const targetLabel = t('reports_lib.target_pct', { pct: rateText(rates.target_pct) });
  return (colours) =>
    themed(
      {
        tooltip: {
          trigger: 'axis',
          renderMode: 'richText',
          valueFormatter: (value: unknown) =>
            typeof value === 'number' ? `${value.toFixed(1)}%` : '—',
        },
        grid: { left: '3%', right: '4%', bottom: '12%', top: 24, containLabel: true },
        xAxis: {
          type: 'category',
          data: rates.months.map((month) => `${shortMonth(month.month)} ${month.year}`),
          axisLabel: { rotate: 30 },
        },
        yAxis: { type: 'value', axisLabel: { formatter: '{value}%' } },
        series: [
          {
            name,
            type: 'line',
            smooth: true,
            data: rates.months.map((month) =>
              month.rate_pct === null || month.rate_pct === undefined
                ? null
                : plotted(month.rate_pct),
            ),
            lineStyle: { color: colours.income, width: 3 },
            itemStyle: { color: colours.income },
            areaStyle: { color: colours.income, opacity: 0.15 },
            markLine: {
              silent: true,
              symbol: 'none',
              lineStyle: { color: colours.accent, type: 'dashed' },
              label: { formatter: targetLabel, color: colours.muted, position: 'insideEndTop' },
              data: [{ yAxis: target }],
            },
          },
        ],
      },
      colours,
    );
}
</script>

<template>
  <report-frame
    :title="t('reports_lib.savings_rate')"
    :description="t('reports_lib.savings_rate_desc')"
    :load="load"
    :is-empty="(rates) => rates.empty"
    :csv="csv"
  >
    <template #controls>
      <q-select
        v-model="months"
        :options="monthOptions"
        emit-value
        map-options
        :label="t('reports_lib.months')"
        class="rates-months"
      />
    </template>
    <template #default="{ report, currency }">
      <report-row-box>
        <report-figure
          :label="t('reports_lib.latest_rate')"
          :value="rateText(latest(report)?.rate_pct)"
          icon="percent"
          :tone="latest(report)?.meets_target ? 'in' : 'warn'"
        />
        <report-figure
          :label="t('reports_lib.avg_rate')"
          :value="rateText(report.average_pct)"
          icon="bar_chart"
          tone="accent"
        />
      </report-row-box>
      <p class="k-muted spa-text-small rates-note">
        {{ t('reports_lib.average_counts_zero') }} {{ t('reports_lib.last_month_open') }}
      </p>
      <report-chart
        :title="t('reports_lib.rate_over_time')"
        :name="t('reports_lib.rate_over_time')"
        :height="288"
        :build="chart(report)"
      />
      <report-row-box wide>
        <report-table
          :title="t('reports_lib.months_table')"
          icon="calendar_month"
          :columns="columns()"
          :rows="rows(report, currency)"
        />
      </report-row-box>
    </template>
  </report-frame>
</template>

<style scoped>
.rates-months {
  width: 128px;
}
.rates-note {
  margin: 0;
}
</style>
