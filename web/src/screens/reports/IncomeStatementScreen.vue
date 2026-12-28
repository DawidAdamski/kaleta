<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The income statement of one month: income, expenses and the net, the categories
 * as bars, a table of each side, and the loan money that is neither (KAL-DBT-004).
 * The cash-flow statement was the same figures under other names; its address leads
 * here now.
 */
import { api } from '../../api/client';
import type { ChartColours, ChartOption } from '../../components/charts';
import type { components } from '../../generated/api';
import { t, type MessageKey } from '../../i18n';
import { moneyText } from '../../money';
import { netTone } from '../transactions/ledgerText';
import { twoDigits, type CsvFile } from './csv';
import type { FigureTone, ReportColumn, ReportRow } from './parts';
import { monthQuery, type ReportPeriod } from './period';
import { TOOLTIP, VALUE_LABEL, plotted, themed } from './reportChart';
import ReportChart from './ReportChart.vue';
import ReportFigure from './ReportFigure.vue';
import ReportFrame from './ReportFrame.vue';
import ReportRowBox from './ReportRow.vue';
import ReportTable from './ReportTable.vue';

type Statement = components['schemas']['IncomeStatementResponse'];
type Line = components['schemas']['CategoryAmountResponse'];
type Loan = components['schemas']['LoanLineResponse'];

function load(period: ReportPeriod | null) {
  return api.GET('/api/v1/reports/income-statement', {
    params: { query: monthQuery(period) },
  });
}

function isEmpty(statement: Statement): boolean {
  return (
    (statement.income_by_category ?? []).length === 0 &&
    (statement.expense_by_category ?? []).length === 0 &&
    (statement.loans ?? []).length === 0
  );
}

const LOAN_NAMES: Readonly<Record<Loan['direction'], MessageKey>> = {
  out: 'reports_lib.loans_out',
  in: 'reports_lib.loans_in',
};

function columns(): ReportColumn[] {
  return [
    { key: 'category', label: t('common.category') },
    { key: 'amount', label: t('common.amount'), figures: true },
  ];
}

function rows(lines: readonly Line[], currency: string): ReportRow[] {
  return lines.map((line, index) => ({
    id: index,
    cells: { category: line.category, amount: moneyText(line.amount, currency) },
  }));
}

function loanRows(loans: readonly Loan[], currency: string): ReportRow[] {
  return loans.map((loan) => ({
    id: loan.direction,
    cells: { category: t(LOAN_NAMES[loan.direction]), amount: moneyText(loan.amount, currency) },
  }));
}

/** Net income in green when it is more than nothing, in red when less. */
function netFigureTone(net: string): FigureTone {
  const tone = netTone(net);
  if (tone === 'k-amount--in') return 'in';
  return tone === 'k-amount--out' ? 'out' : 'neutral';
}

function csv(statement: Statement): CsvFile {
  const income = statement.income_by_category ?? [];
  const expense = statement.expense_by_category ?? [];
  return {
    name: `income_statement_${statement.year}_${twoDigits(statement.month)}.csv`,
    header: [t('common.type'), t('common.category'), t('common.amount')],
    rows: [
      ...income.map((line) => ['income', line.category, line.amount]),
      ...expense.map((line) => ['expense', line.category, line.amount]),
      ...(statement.loans ?? []).map((loan) => [
        'loan',
        t(LOAN_NAMES[loan.direction]),
        loan.amount,
      ]),
    ],
  };
}

/** A bar per category, income first, as the old page drew them. */
function chart(statement: Statement): (colours: ChartColours) => ChartOption {
  const income = statement.income_by_category ?? [];
  const expense = statement.expense_by_category ?? [];
  const incomeName = t('common.income');
  const expenseName = t('common.expense');
  return (colours) =>
    themed(
      {
        tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, ...TOOLTIP },
        legend: { data: [incomeName, expenseName], bottom: 0 },
        grid: { left: '3%', right: '4%', bottom: 48, top: 16, containLabel: true },
        xAxis: {
          type: 'category',
          data: [...income, ...expense].map((line) => line.category),
          axisLabel: { rotate: 30, width: 120, overflow: 'truncate', interval: 0 },
        },
        yAxis: { type: 'value', axisLabel: VALUE_LABEL },
        series: [
          {
            name: incomeName,
            type: 'bar',
            stack: 'statement',
            itemStyle: { color: colours.income },
            data: [...income.map((line) => plotted(line.amount)), ...expense.map(() => 0)],
          },
          {
            name: expenseName,
            type: 'bar',
            stack: 'statement',
            itemStyle: { color: colours.expense },
            data: [...income.map(() => 0), ...expense.map((line) => plotted(line.amount))],
          },
        ],
      },
      colours,
    );
}
</script>

<template>
  <report-frame
    :title="t('reports_lib.income_statement')"
    :description="t('reports_lib.income_statement_desc')"
    :periods="['month']"
    :load="load"
    :is-empty="isEmpty"
    :csv="csv"
  >
    <template #default="{ report, currency }">
      <report-row-box>
        <report-figure
          :label="t('reports_lib.total_income')"
          :value="moneyText(report.total_income, currency)"
          icon="trending_up"
          tone="in"
        />
        <report-figure
          :label="t('reports_lib.total_expenses')"
          :value="moneyText(report.total_expenses, currency)"
          icon="trending_down"
          tone="out"
        />
        <report-figure
          :label="t('reports_lib.net_income')"
          :value="moneyText(report.net, currency)"
          icon="account_balance_wallet"
          :tone="netFigureTone(report.net)"
        />
      </report-row-box>
      <report-chart
        :title="t('reports_lib.category_breakdown')"
        :name="t('reports_lib.category_breakdown')"
        :build="chart(report)"
      />
      <report-row-box wide>
        <report-table
          :title="t('common.income')"
          tone="in"
          :columns="columns()"
          :rows="rows(report.income_by_category ?? [], currency)"
        />
        <report-table
          :title="t('common.expense')"
          tone="out"
          :columns="columns()"
          :rows="rows(report.expense_by_category ?? [], currency)"
        />
        <report-table
          v-if="(report.loans ?? []).length > 0"
          :title="t('reports_lib.loans')"
          tone="warn"
          :columns="columns()"
          :rows="loanRows(report.loans ?? [], currency)"
        />
      </report-row-box>
    </template>
  </report-frame>
</template>
