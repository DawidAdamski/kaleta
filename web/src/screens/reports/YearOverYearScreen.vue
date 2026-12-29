<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * One year against the year before, month by month, on expenses or on income: the
 * two totals, the difference, and the months as pairs of bars. For a year in
 * progress the API compares its months so far with the same months of the year
 * before, and the page says so; it also says whether the difference is good news
 * (less spent, more earned), which the old page got wrong for income.
 */
import { computed, ref } from 'vue';
import { api } from '../../api/client';
import type { ChartColours, ChartOption } from '../../components/charts';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { moneyText } from '../../money';
import type { CsvFile } from './csv';
import type { FigureTone } from './parts';
import { MONTHS, monthName, type ReportPeriod } from './period';
import { rateCell, shortMonth } from './rates';
import { TOOLTIP, VALUE_LABEL, plotted, themed } from './reportChart';
import ReportChart from './ReportChart.vue';
import ReportFigure from './ReportFigure.vue';
import ReportFrame from './ReportFrame.vue';
import ReportRowBox from './ReportRow.vue';

type Comparison = components['schemas']['YoYComparisonResponse'];
type Basis = Comparison['basis'];

const basis = ref<Basis>('expense');
const basisOptions = computed(() => [
  { value: 'expense', label: t('common.expense') },
  { value: 'income', label: t('common.income') },
]);

const load = computed(() => {
  const chosen = basis.value;
  return (period: ReportPeriod | null) => {
    if (period?.kind !== 'year') throw new Error('Year over year shows one year');
    return api.GET('/api/v1/reports/yoy', {
      params: { query: { year: period.year, basis: chosen } },
    });
  };
});

/** Good news in green, bad in red, no change in neither: the API decides which. */
function deltaTone(comparison: Comparison): FigureTone {
  if (comparison.favourable === true) return 'in';
  return comparison.favourable === false ? 'out' : 'neutral';
}

function csv(comparison: Comparison): CsvFile {
  return {
    name: `yoy_${comparison.year}.csv`,
    header: [
      t('common.month'),
      String(comparison.year),
      String(comparison.year - 1),
      t('reports_lib.delta'),
      'delta_pct',
    ],
    rows: comparison.rows.map((row) => [
      shortMonth(row.month),
      row.this_year,
      row.last_year,
      row.delta,
      rateCell(row.delta_pct),
    ]),
  };
}

/** The year's months in ink, the year before's in grey, as the old page drew them. */
function chart(comparison: Comparison): (colours: ChartColours) => ChartOption {
  const thisYear = String(comparison.year);
  const lastYear = String(comparison.year - 1);
  return (colours) =>
    themed(
      {
        tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, ...TOOLTIP },
        legend: { data: [thisYear, lastYear], bottom: 0 },
        grid: { left: '3%', right: '4%', bottom: 40, top: 16, containLabel: true },
        xAxis: { type: 'category', data: MONTHS.map(shortMonth) },
        yAxis: { type: 'value', axisLabel: VALUE_LABEL },
        series: [
          {
            name: thisYear,
            type: 'bar',
            itemStyle: { color: colours.ink },
            data: comparison.rows.map((row) => plotted(row.this_year)),
          },
          {
            name: lastYear,
            type: 'bar',
            itemStyle: { color: colours.neutralBar },
            data: comparison.rows.map((row) => plotted(row.last_year)),
          },
        ],
      },
      colours,
    );
}
</script>

<template>
  <report-frame
    :title="t('reports_lib.yoy')"
    :description="t('reports_lib.yoy_desc')"
    :periods="['year']"
    :load="load"
    :is-empty="(comparison) => comparison.empty"
    :csv="csv"
  >
    <template #controls>
      <q-select
        v-model="basis"
        :options="basisOptions"
        emit-value
        map-options
        :label="t('reports_lib.basis')"
        class="yoy-basis"
      />
    </template>
    <template #default="{ report, currency }">
      <report-row-box>
        <report-figure
          :label="String(report.year)"
          :value="moneyText(report.this_year_to_date, currency)"
          icon="today"
          tone="accent"
        />
        <report-figure
          :label="String(report.year - 1)"
          :value="moneyText(report.last_year_same_months, currency)"
          icon="history"
        />
        <report-figure
          :label="t('reports_lib.delta')"
          :value="moneyText(report.delta_to_date, currency)"
          icon="trending_flat"
          :tone="deltaTone(report)"
        />
      </report-row-box>
      <p v-if="report.months_compared < 12" class="k-muted spa-text-small yoy-note">
        {{
          t('reports_lib.yoy_to_date', {
            month: monthName(report.months_compared),
            year: report.year,
            last_year: report.year - 1,
            total: moneyText(report.total_last_year, currency),
          })
        }}
      </p>
      <report-chart
        :title="t('reports_lib.yoy')"
        :name="t('reports_lib.yoy')"
        :build="chart(report)"
      />
    </template>
  </report-frame>
</template>

<style scoped>
.yoy-basis {
  width: 176px;
}
.yoy-note {
  margin: 0;
}
</style>
