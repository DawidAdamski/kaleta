<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * A year's income, expenses, net and savings rate — up to today for this year, the
 * whole year for another, and the page names the days — with the ten largest
 * expense categories as a ring. A slice's share is of all the year's expenses, as
 * the API gives it, not of the ten drawn.
 */
import { api } from '../../api/client';
import type { ChartColours, ChartOption } from '../../components/charts';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { moneyText } from '../../money';
import { fullDate } from '../forecast/forecastText';
import { netTone } from '../transactions/ledgerText';
import type { CsvFile } from './csv';
import type { FigureTone } from './parts';
import type { ReportPeriod } from './period';
import { rateFigure, rateText } from './rates';
import { plotted, themed } from './reportChart';
import ReportChart from './ReportChart.vue';
import ReportFigure from './ReportFigure.vue';
import ReportFrame from './ReportFrame.vue';
import ReportRowBox from './ReportRow.vue';

type Summary = components['schemas']['YTDSummaryResponse'];

function load(period: ReportPeriod | null) {
  if (period?.kind !== 'year') throw new Error('The year-to-date summary shows one year');
  return api.GET('/api/v1/reports/ytd', { params: { query: { year: period.year } } });
}

/** The net in green when it is more than nothing, in red when less. */
function netFigureTone(net: string): FigureTone {
  const tone = netTone(net);
  if (tone === 'k-amount--in') return 'in';
  return tone === 'k-amount--out' ? 'out' : 'neutral';
}

function csv(summary: Summary): CsvFile {
  return {
    name: `ytd_summary_${summary.year}.csv`,
    header: ['kind', 'label', t('common.amount')],
    rows: [
      ['income', '', summary.income],
      ['expenses', '', summary.expenses],
      ['net', '', summary.net],
      ['savings_rate_pct', '', rateFigure(summary.savings_rate_pct)],
      ...summary.top_expense_categories.map((line) => ['category', line.category, line.amount]),
    ],
  };
}

interface Slice {
  readonly name: string;
  readonly value: number;
  /** What the tooltip says: the amount and the share of all expenses. */
  readonly text: string;
}

function chart(summary: Summary, currency: string): (colours: ChartColours) => ChartOption {
  const slices: Slice[] = summary.top_expense_categories.map((line) => ({
    name: line.category,
    value: plotted(line.amount),
    text: t('reports_lib.share_of_expenses', {
      name: line.category,
      amount: moneyText(line.amount, currency),
      share: rateText(line.share_pct),
    }),
  }));
  return (colours) =>
    themed(
      {
        tooltip: {
          trigger: 'item',
          renderMode: 'richText',
          formatter: (params: unknown) => {
            const index = (params as { dataIndex?: number }).dataIndex ?? -1;
            return slices[index]?.text ?? '';
          },
        },
        // The old page's six colours, the band's included, so that ten slices repeat less.
        color: [
          colours.ink,
          colours.accent,
          colours.income,
          colours.expense,
          colours.neutralBar,
          colours.band,
        ],
        series: [
          {
            type: 'pie',
            radius: ['30%', '65%'],
            data: slices.map(({ name, value }) => ({ name, value })),
            // Names stand at the chart's edges and are cut short, so a phone shows them whole.
            label: {
              color: colours.muted,
              alignTo: 'edge',
              edgeDistance: 8,
              width: 96,
              overflow: 'truncate',
            },
            itemStyle: { borderColor: colours.surface, borderWidth: 1 },
          },
        ],
      },
      colours,
    );
}
</script>

<template>
  <report-frame
    :title="t('reports_lib.ytd_summary')"
    :description="t('reports_lib.ytd_summary_desc')"
    :periods="['year']"
    :load="load"
    :is-empty="(summary) => summary.empty"
    :csv="csv"
  >
    <template #default="{ report, currency }">
      <p class="k-muted spa-text-small ytd-days">
        {{
          t('reports_lib.ytd_days', { start: fullDate(report.start), end: fullDate(report.end) })
        }}
      </p>
      <report-row-box>
        <report-figure
          :label="t('reports_lib.ytd_income')"
          :value="moneyText(report.income, currency)"
          icon="trending_up"
          tone="in"
        />
        <report-figure
          :label="t('reports_lib.ytd_expenses')"
          :value="moneyText(report.expenses, currency)"
          icon="trending_down"
          tone="out"
        />
        <report-figure
          :label="t('reports_lib.ytd_net')"
          :value="moneyText(report.net, currency)"
          icon="account_balance"
          :tone="netFigureTone(report.net)"
        />
        <report-figure
          :label="t('reports_lib.savings_rate')"
          :value="rateText(report.savings_rate_pct)"
          icon="savings"
          tone="accent"
        />
      </report-row-box>
      <report-chart
        v-if="report.top_expense_categories.length > 0"
        :title="t('reports_lib.top_expense_cats')"
        :name="t('reports_lib.top_expense_cats')"
        :build="chart(report, currency)"
      />
    </template>
  </report-frame>
</template>

<style scoped>
.ytd-days {
  margin: 0;
}
</style>
