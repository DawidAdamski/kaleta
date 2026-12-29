<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The payment schedule, every month of it: up to 600 rows, so the table draws only
 * the rows in sight (a virtual scroll, as the NiceGUI page's `ui.table` did) inside
 * a box of 420px. The Extra column is there when the loan is overpaid.
 */
import type { QTableColumn } from 'quasar';
import { computed } from 'vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { moneyText } from '../../money';
import { monthText } from './calculatorText';

type Month = components['schemas']['SimulatedMonth'];
type Row = Record<'id' | 'month' | 'date' | Amount, string | number>;
type Amount = 'payment' | 'principal' | 'interest' | 'extra' | 'balance';

const props = defineProps<{ months: readonly Month[]; overpaid: boolean; currency: string }>();

const FIGURES = 'k-mono spa-text-cell';
const AMOUNTS: readonly Amount[] = ['payment', 'principal', 'interest', 'extra', 'balance'];

const columns = computed((): QTableColumn<Row>[] => {
  const figure = (name: Amount): QTableColumn<Row> => ({
    name,
    field: name,
    label: t(`credit_calculator.col_${name}`),
    align: 'right',
    classes: FIGURES,
  });
  return [
    {
      name: 'month',
      field: 'month',
      label: t('credit_calculator.col_month'),
      align: 'right',
      classes: FIGURES,
    },
    {
      name: 'date',
      field: 'date',
      label: t('credit_calculator.col_date'),
      align: 'left',
      classes: 'spa-text-cell',
    },
    ...AMOUNTS.filter((name) => name !== 'extra' || props.overpaid).map(figure),
  ];
});

const rows = computed((): Row[] =>
  props.months.map((month) => {
    const row: Row = {
      id: month.month,
      month: month.month,
      date: monthText(month.date),
      payment: '',
      principal: '',
      interest: '',
      extra: '',
      balance: '',
    };
    for (const name of AMOUNTS) row[name] = moneyText(month[name], props.currency);
    return row;
  }),
);

const ALL_ROWS = { rowsPerPage: 0 };
</script>

<template>
  <q-table
    class="k-table schedule-table"
    flat
    dense
    virtual-scroll
    hide-pagination
    row-key="id"
    :rows="rows"
    :columns="columns"
    :pagination="ALL_ROWS"
    :rows-per-page-options="[0]"
  />
</template>

<style scoped>
.schedule-table {
  max-height: 420px;
  background: transparent;
}
</style>
