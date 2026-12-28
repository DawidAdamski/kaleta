<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The largest expenses of the last 30, 90, 180 or 365 days, 25, 50 or 100 of them,
 * each with a link to the ledger on its day and account. The window ends today: what
 * the API lists has happened, and is spending (KAL-RPT-301).
 */
import { computed, ref } from 'vue';
import { api } from '../../api/client';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { moneyText } from '../../money';
import AppLink from '../../shell/AppLink.vue';
import type { CsvFile } from './csv';
import type { ReportColumn, ReportRow } from './parts';
import ReportFrame from './ReportFrame.vue';
import ReportTable from './ReportTable.vue';

type Report = components['schemas']['LargestExpensesResponse'];

const DAYS = [30, 90, 180, 365] as const;
const LIMITS = [25, 50, 100] as const;
const dayOptions = DAYS.map((value) => ({ value, label: String(value) }));
const limitOptions = LIMITS.map((value) => ({ value, label: String(value) }));

const days = ref<number>(90);
const limit = ref<number>(50);

const load = computed(() => {
  const query = { days: days.value, limit: limit.value };
  return () => api.GET('/api/v1/reports/largest-transactions', { params: { query } });
});

function isEmpty(report: Report): boolean {
  return report.rows.length === 0;
}

function columns(): ReportColumn[] {
  return [
    { key: 'date', label: t('common.date'), nowrap: true },
    { key: 'account', label: t('common.account') },
    { key: 'category', label: t('common.category') },
    { key: 'description', label: t('common.description') },
    { key: 'amount', label: t('common.amount'), figures: true },
  ];
}

function rows(report: Report, currency: string): ReportRow[] {
  return report.rows.map((expense) => ({
    id: expense.id,
    cells: {
      date: expense.date,
      account: expense.account,
      category: expense.category,
      description: expense.description,
      amount: moneyText(expense.amount, currency),
    },
  }));
}

/** The ledger on the expense's day and account, where it is one of a few rows. */
function ledgerPath(report: Report, row: ReportRow): string {
  const expense = report.rows.find((one) => one.id === row.id);
  if (expense === undefined) return '/transactions';
  const query = new URLSearchParams({
    account_id: String(expense.account_id),
    date_from: expense.date,
    date_to: expense.date,
    type: 'expense',
  });
  return `/transactions?${query.toString()}`;
}

function csv(report: Report): CsvFile {
  return {
    name: 'largest_transactions.csv',
    header: [
      t('common.date'),
      t('common.account'),
      t('common.category'),
      t('common.description'),
      t('common.amount'),
    ],
    rows: report.rows.map((expense) => [
      expense.date,
      expense.account,
      expense.category,
      expense.description,
      expense.amount,
    ]),
  };
}
</script>

<template>
  <report-frame
    :title="t('reports_lib.largest_transactions')"
    :description="t('reports_lib.largest_transactions_desc')"
    :load="load"
    :is-empty="isEmpty"
    :csv="csv"
  >
    <template #controls>
      <q-select
        v-model="days"
        :options="dayOptions"
        emit-value
        map-options
        :label="t('reports_lib.days_back')"
        class="largest-select"
      />
      <q-select
        v-model="limit"
        :options="limitOptions"
        emit-value
        map-options
        :label="t('reports_lib.limit')"
        class="largest-select"
      />
    </template>
    <template #default="{ report, currency }">
      <p class="k-muted spa-text-small largest-window">
        {{ t('reports_lib.largest_window', { start: report.start, end: report.end }) }}
      </p>
      <report-table
        :title="t('reports_lib.largest_expenses')"
        icon="trending_down"
        tone="out"
        :columns="columns()"
        :rows="rows(report, currency)"
      >
        <template #cell-date="{ row }">
          <app-link
            :path="ledgerPath(report, row)"
            class="k-accent-text"
            :aria-label="t('reports_lib.open_in_ledger', { date: row.cells.date ?? '' })"
          >
            {{ row.cells.date }}
          </app-link>
        </template>
      </report-table>
    </template>
  </report-frame>
</template>

<style scoped>
.largest-select {
  width: 128px;
}
.largest-window {
  margin: 0;
}
</style>
