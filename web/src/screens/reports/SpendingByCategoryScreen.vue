<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Spending by category over a range of days, both included: a donut of the shares and
 * a table of each category's amount and share, largest first, as the API ranks them.
 */
import { api } from '../../api/client';
import type { ChartColours, ChartOption } from '../../components/charts';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { moneyText } from '../../money';
import type { CsvFile } from './csv';
import type { ReportColumn, ReportRow } from './parts';
import type { ReportPeriod } from './period';
import { rangeQuery } from './periodQuery';
import { TOOLTIP, plotted } from './reportChart';
import ReportChart from './ReportChart.vue';
import ReportFrame from './ReportFrame.vue';
import ReportTable from './ReportTable.vue';

type Spending = components['schemas']['SpendingByCategoryResponse'];

function load(period: ReportPeriod | null) {
  return api.GET('/api/v1/reports/spending-by-category', {
    params: { query: rangeQuery(period) },
  });
}

function isEmpty(spending: Spending): boolean {
  return spending.rows.length === 0;
}

const ONE_PLACE = new Intl.NumberFormat('en-US', {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
  useGrouping: false,
});

/** `75.0`: a share as the API sends it (`75.00`), to one place. */
function shareText(share: string): string {
  return ONE_PLACE.format(share as `${number}`);
}

function columns(): ReportColumn[] {
  return [
    { key: 'category', label: t('common.category') },
    { key: 'amount', label: t('common.amount'), figures: true },
    { key: 'share', label: '%', figures: true },
  ];
}

function rows(spending: Spending, currency: string): ReportRow[] {
  return spending.rows.map((row, index) => ({
    id: index,
    cells: {
      category: row.category,
      amount: moneyText(row.amount, currency),
      share: `${shareText(row.share_pct)}%`,
    },
  }));
}

function csv(spending: Spending): CsvFile {
  return {
    name: `spending_by_category_${spending.start}_${spending.last}.csv`,
    header: [t('common.category'), t('common.amount'), 'share_pct'],
    rows: spending.rows.map((row) => [row.category, row.amount, shareText(row.share_pct)]),
  };
}

/**
 * A donut in ECharts' own palette, as the old page drew it: the theme has five series
 * colours, and a month has more categories than that.
 */
function chart(spending: Spending): (colours: ChartColours) => ChartOption {
  const name = t('reports_lib.spending_by_category');
  return (colours) => ({
    tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)', ...TOOLTIP },
    // One scrolling row under the ring: a column beside it overlapped the ring on a phone.
    legend: {
      type: 'scroll',
      orient: 'horizontal',
      left: 'center',
      bottom: 0,
      textStyle: { color: colours.muted, width: 140, overflow: 'truncate' },
      pageTextStyle: { color: colours.muted },
    },
    series: [
      {
        name,
        type: 'pie',
        radius: ['38%', '66%'],
        center: ['50%', '45%'],
        avoidLabelOverlap: true,
        itemStyle: { borderRadius: 6, borderWidth: 2, borderColor: colours.surface },
        label: { show: false },
        data: spending.rows.map((row) => ({ name: row.category, value: plotted(row.amount) })),
      },
    ],
  });
}
</script>

<template>
  <report-frame
    :title="t('reports_lib.spending_by_category')"
    :description="t('reports_lib.spending_by_category_desc')"
    :periods="['range']"
    :load="load"
    :is-empty="isEmpty"
    :csv="csv"
  >
    <template #default="{ report, currency }">
      <report-chart
        :title="t('reports_lib.spend_distribution')"
        :name="t('reports_lib.spend_distribution')"
        :build="chart(report)"
        :height="384"
      />
      <report-table
        :title="t('reports_lib.spending_by_category')"
        tone="out"
        :columns="columns()"
        :rows="rows(report, currency)"
      />
    </template>
  </report-frame>
</template>
