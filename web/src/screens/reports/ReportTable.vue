<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * A table of a report under its title: one row per line of the answer, every cell a
 * text the report has written already (an amount with `moneyText`). A cell that needs
 * more, such as a link, takes the slot `cell-<key>`. Long names wrap; figures and a
 * `nowrap` column do not. A table wider than its card scrolls inside it.
 */
import { t } from '../../i18n';
import { toneClass, type FigureTone, type ReportColumn, type ReportRow } from './parts';

withDefaults(
  defineProps<{
    title: string;
    columns: readonly ReportColumn[];
    rows: readonly ReportRow[];
    icon?: string;
    tone?: FigureTone;
  }>(),
  { icon: 'label', tone: 'neutral' },
);
defineSlots<Record<`cell-${string}`, (scope: { row: ReportRow }) => unknown>>();

function cellClass(column: ReportColumn): string {
  if (column.figures === true) return 'text-right k-mono report-figures';
  return column.nowrap === true ? 'text-left report-figures' : 'text-left report-name';
}
</script>

<template>
  <q-card flat class="k-surface report-table">
    <div class="report-table-head k-hairline-bottom">
      <q-icon :name="icon" size="20px" :class="toneClass(tone)" />
      <h3 class="k-heading spa-text-subheading">{{ title }}</h3>
    </div>
    <div v-if="rows.length === 0" class="k-muted spa-text-body report-table-none">
      {{ t('common.none') }}
    </div>
    <q-markup-table v-else flat dense separator="horizontal" class="k-table report-table-body">
      <thead>
        <tr>
          <th
            v-for="column in columns"
            :key="column.key"
            :class="column.figures ? 'text-right' : 'text-left'"
          >
            {{ column.label }}
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="row.id">
          <td
            v-for="column in columns"
            :key="column.key"
            class="spa-text-cell"
            :class="cellClass(column)"
          >
            <slot :name="`cell-${column.key}`" :row="row">{{ row.cells[column.key] }}</slot>
          </td>
        </tr>
      </tbody>
    </q-markup-table>
  </q-card>
</template>

<style scoped>
.report-table {
  border-radius: 12px;
  overflow: hidden;
}
.report-table-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 16px;
}
.report-table-none {
  padding: 8px 16px;
}
.report-table-body {
  background: transparent;
  /* A table wider than a phone scrolls inside its card instead of being cut off. */
  overflow-x: auto;
}
.report-name {
  white-space: normal;
  overflow-wrap: anywhere;
}
.report-figures {
  white-space: nowrap;
}
</style>
