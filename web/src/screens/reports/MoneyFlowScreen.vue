<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Money flow: income through the budget (or through the accounts) into expenses, for
 * a month, a year or a range of days, as a Sankey. The server names the nodes, in the
 * member's language and each once: the chart knows a node by its name. The net leaves
 * loan money out, so the loan money stands beside it (KAL-RPT-102).
 */
import { computed, ref } from 'vue';
import { api } from '../../api/client';
import type { ChartColours, ChartOption } from '../../components/charts';
import type { components } from '../../generated/api';
import { t, type MessageKey } from '../../i18n';
import { moneyText } from '../../money';
import type { CsvFile } from './csv';
import type { FigureTone } from './parts';
import type { ReportPeriod } from './period';
import { periodQuery } from './periodQuery';
import { TOOLTIP, plotted } from './reportChart';
import ReportChart from './ReportChart.vue';
import ReportFigure from './ReportFigure.vue';
import ReportFrame from './ReportFrame.vue';
import ReportRowBox from './ReportRow.vue';

type Flow = components['schemas']['MoneyFlowResponse'];
type Loan = components['schemas']['LoanLineResponse'];
type View = 'budget' | 'accounts';

const view = ref<View>('budget');
const depth = ref(1);
/** How many categories each side keeps; 0 keeps them all. */
const topN = ref(12);

const viewOptions = [
  { value: 'budget', label: t('money_flow.view_budget') },
  { value: 'accounts', label: t('money_flow.view_accounts') },
];
const depthOptions = [
  { value: 1, label: t('money_flow.depth_top') },
  { value: 2, label: t('money_flow.depth_expand') },
];
const topOptions = [
  { value: 8, label: '8' },
  { value: 12, label: '12' },
  { value: 20, label: '20' },
  { value: 0, label: t('money_flow.top_n_all') },
];

const load = computed(() => {
  const query = { mode: view.value, depth: depth.value, top_n: topN.value };
  return (period: ReportPeriod | null) =>
    api.GET('/api/v1/reports/money-flow', {
      params: { query: { ...periodQuery(period), ...query } },
    });
});

function isEmpty(flow: Flow): boolean {
  return (flow.nodes ?? []).length === 0;
}

const OUTCOME: Readonly<
  Record<Flow['outcome'], { name: MessageKey; icon: string; tone: FigureTone }>
> = {
  surplus: { name: 'money_flow.surplus', icon: 'savings', tone: 'in' },
  deficit: { name: 'money_flow.deficit', icon: 'account_balance_wallet', tone: 'warn' },
};

const LOAN_NAMES: Readonly<Record<Loan['direction'], MessageKey>> = {
  out: 'reports_lib.loans_out',
  in: 'reports_lib.loans_in',
};

/** Each link by the labels of its ends, as the chart and the file name the nodes. */
function labelled(flow: Flow): { source: string; target: string; amount: string }[] {
  const labels = new Map((flow.nodes ?? []).map((node) => [node.id, node.label]));
  return (flow.links ?? []).map((link) => ({
    source: labels.get(link.source) ?? link.source,
    target: labels.get(link.target) ?? link.target,
    amount: link.amount,
  }));
}

function csv(flow: Flow): CsvFile {
  return {
    name: `money_flow_${flow.period_label.replace(/ /g, '_')}.csv`,
    header: ['source', 'target', 'amount'],
    rows: labelled(flow).map((link) => [link.source, link.target, link.amount]),
  };
}

/** Money comes in green, goes out red; the budget, the surplus and accounts in the accent. */
function kindColour(kind: string, colours: ChartColours): string {
  if (kind === 'source' || kind === 'deficit') return colours.income;
  return kind === 'sink' ? colours.expense : colours.accent;
}

function chart(flow: Flow): (colours: ChartColours) => ChartOption {
  const nodes = flow.nodes ?? [];
  const kinds = new Map(nodes.map((node) => [node.label, node.kind]));
  const links = labelled(flow);
  return (colours) => {
    const colourOf = (label: string) => kindColour(kinds.get(label) ?? 'pool', colours);
    return {
      tooltip: { trigger: 'item', ...TOOLTIP },
      series: [
        {
          type: 'sankey',
          emphasis: { focus: 'adjacency' },
          nodeAlign: 'justify',
          // Room for the names of the last column, which stand to its right.
          left: 16,
          right: 120,
          lineStyle: { curveness: 0.5 },
          label: { color: colours.ink, width: 112, overflow: 'truncate' },
          data: nodes.map((node) => ({
            name: node.label,
            itemStyle: { color: kindColour(node.kind, colours) },
          })),
          links: links.map((link) => ({
            source: link.source,
            target: link.target,
            value: plotted(link.amount),
            lineStyle: {
              opacity: 0.45,
              color: {
                type: 'linear',
                x: 0,
                y: 0,
                x2: 1,
                y2: 0,
                colorStops: [
                  { offset: 0, color: colourOf(link.source) },
                  { offset: 1, color: colourOf(link.target) },
                ],
              },
            },
          })),
        },
      ],
    };
  };
}
</script>

<template>
  <report-frame
    :title="t('reports_lib.money_flow')"
    :description="t('reports_lib.money_flow_desc')"
    :periods="['month', 'year', 'range']"
    :load="load"
    :is-empty="isEmpty"
    :csv="csv"
  >
    <template #controls>
      <q-select
        v-model="view"
        :options="viewOptions"
        emit-value
        map-options
        :label="t('money_flow.view')"
        class="flow-view"
      />
      <q-select
        v-model="depth"
        :options="depthOptions"
        emit-value
        map-options
        :label="t('money_flow.depth')"
        class="flow-depth"
      />
      <q-select
        v-model="topN"
        :options="topOptions"
        emit-value
        map-options
        :label="t('money_flow.top_n')"
        class="flow-top"
      />
    </template>
    <template #default="{ report, currency }">
      <report-row-box>
        <report-figure
          :label="t('reports_lib.total_income')"
          :value="moneyText(report.total_in, currency)"
          icon="south_west"
          tone="in"
        />
        <report-figure
          :label="t('reports_lib.total_expenses')"
          :value="moneyText(report.total_out, currency)"
          icon="north_east"
          tone="out"
        />
        <report-figure
          :label="t(OUTCOME[report.outcome].name)"
          :value="moneyText(report.outcome_amount, currency)"
          :icon="OUTCOME[report.outcome].icon"
          :tone="OUTCOME[report.outcome].tone"
        />
        <report-figure
          v-for="loan in report.loans"
          :key="loan.direction"
          :label="t(LOAN_NAMES[loan.direction])"
          :value="moneyText(loan.amount, currency)"
          icon="handshake"
          tone="warn"
        />
        <report-figure
          v-if="report.mode === 'accounts'"
          :label="t('money_flow.transfers')"
          :value="moneyText(report.total_transfers ?? '0', currency)"
          icon="swap_horiz"
          tone="accent"
        />
      </report-row-box>
      <report-chart
        :title="t('money_flow.chart_title', { period: report.period_label })"
        :name="t('money_flow.chart_title', { period: report.period_label })"
        :build="chart(report)"
        :height="520"
      />
    </template>
  </report-frame>
</template>

<style scoped>
.flow-view {
  width: 176px;
}
.flow-depth {
  width: 208px;
}
.flow-top {
  width: 144px;
}
</style>
