<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The twenty payees the member spent most with over a range of days, both included:
 * bars, the largest on top, and a table with how many transactions each took.
 * Expenses without a payee are not counted, and the page says so.
 */
import { api } from '../../api/client';
import type { ChartColours, ChartOption } from '../../components/charts';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { countText, moneyText } from '../../money';
import type { CsvFile } from './csv';
import type { ReportColumn, ReportRow } from './parts';
import type { ReportPeriod } from './period';
import { rangeQuery } from './periodQuery';
import { TOOLTIP, VALUE_LABEL, plotted, themed } from './reportChart';
import ReportChart from './ReportChart.vue';
import ReportFrame from './ReportFrame.vue';
import ReportTable from './ReportTable.vue';

type Merchant = components['schemas']['MerchantSpendResponse'];

/** As many as the old page showed. */
const LIMIT = 20;

function load(period: ReportPeriod | null) {
  return api.GET('/api/v1/reports/top-merchants', {
    params: { query: { ...rangeQuery(period), limit: LIMIT } },
  });
}

function isEmpty(merchants: Merchant[]): boolean {
  return merchants.length === 0;
}

function columns(): ReportColumn[] {
  return [
    { key: 'name', label: t('transactions.payee_field') },
    { key: 'amount', label: t('common.amount'), figures: true },
    { key: 'count', label: t('reports_lib.transaction_count'), figures: true },
  ];
}

function rows(merchants: Merchant[], currency: string): ReportRow[] {
  return merchants.map((merchant, index) => ({
    id: index,
    cells: {
      name: merchant.name,
      amount: moneyText(merchant.amount, currency),
      count: countText(merchant.count),
    },
  }));
}

function csv(merchants: Merchant[]): CsvFile {
  return {
    name: 'top_merchants.csv',
    header: [t('transactions.payee_field'), t('common.amount'), t('reports_lib.transaction_count')],
    rows: merchants.map((merchant) => [merchant.name, merchant.amount, String(merchant.count)]),
  };
}

/** A bar's height in the old page's measure: 30 px a payee, never under 300. */
function height(merchants: Merchant[]): number {
  return Math.max(300, 30 * merchants.length);
}

function chart(merchants: Merchant[]): (colours: ChartColours) => ChartOption {
  // The largest on top: the category axis draws from the bottom up.
  const upward = [...merchants].reverse();
  const name = t('common.amount');
  return (colours) =>
    themed(
      {
        tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, ...TOOLTIP },
        grid: { left: '3%', right: '4%', bottom: '8%', top: 16, containLabel: true },
        xAxis: { type: 'value', axisLabel: VALUE_LABEL },
        yAxis: {
          type: 'category',
          data: upward.map((merchant) => merchant.name),
          axisLabel: { width: 140, overflow: 'truncate' },
        },
        series: [
          {
            name,
            type: 'bar',
            itemStyle: { color: colours.accent },
            label: { show: true, position: 'right', color: colours.muted },
            data: upward.map((merchant) => plotted(merchant.amount)),
          },
        ],
      },
      colours,
    );
}
</script>

<template>
  <report-frame
    :title="t('reports_lib.top_merchants')"
    :description="t('reports_lib.top_merchants_desc')"
    :periods="['range']"
    :load="load"
    :is-empty="isEmpty"
    :csv="csv"
  >
    <template #default="{ report, currency }">
      <report-chart
        :title="t('reports_lib.top_merchants')"
        :name="t('reports_lib.top_merchants')"
        :build="chart(report)"
        :height="height(report)"
      />
      <report-table
        :title="t('reports_lib.top_merchants')"
        icon="storefront"
        :columns="columns()"
        :rows="rows(report, currency)"
      />
      <div class="k-muted spa-text-small">{{ t('reports_lib.top_merchants_note') }}</div>
    </template>
  </report-frame>
</template>
