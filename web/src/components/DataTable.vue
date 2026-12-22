<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts" generic="Row extends { readonly id: number }">
/**
 * A list as a table: every row on the page, sorted by a click on a heading.
 *
 * The screen draws a row in the `row` slot, with a component of its own. Vue skips
 * that component while its props stay the same, so selecting, opening or sorting
 * redraws only what changed; a table of 1,000 rows depends on it. Reading the list
 * again gives new rows and redraws them all. `selected` holds ids, and ids of rows
 * that are gone do not count; a screen that does not bind it gets no checkboxes.
 */
import type { QTableColumn } from 'quasar';
import { computed } from 'vue';
import { t } from '../i18n';

const props = defineProps<{ rows: readonly Row[]; columns: QTableColumn<Row>[] }>();
defineSlots<{
  row(cells: {
    row: Row;
    selected: boolean;
    open: boolean;
    select: (on: boolean) => void;
    toggle: () => void;
  }): unknown;
}>();
const selected = defineModel<readonly number[]>('selected');

/** The order of `text_key` in `services/text_order.py`, whatever language the page is in. */
const alphabet = new Intl.Collator('pl');

/** Text by the alphabet, numbers by their size. */
function compare(a: unknown, b: unknown): number {
  return typeof a === 'number' && typeof b === 'number'
    ? a - b
    : alphabet.compare(String(a ?? ''), String(b ?? ''));
}

const sortedColumns = computed(() => props.columns.map((column) => ({ sort: compare, ...column })));
const ALL_ROWS = { rowsPerPage: 0 };
const selectedRows = computed(() => {
  const ids = new Set(selected.value ?? []);
  return props.rows.filter((row) => ids.has(row.id));
});

function keepSelected(rows: readonly Row[]): void {
  selected.value = rows.map((row) => row.id);
}

function selectedText(count: number): string {
  return count === 1 ? t('common.one_row_selected') : t('common.rows_selected', { count });
}
</script>

<template>
  <q-table
    class="k-table"
    flat
    bordered
    row-key="id"
    :selection="selected === undefined ? 'none' : 'multiple'"
    hide-pagination
    :rows="rows"
    :columns="sortedColumns"
    :pagination="ALL_ROWS"
    :selected="selectedRows"
    :selected-rows-label="selectedText"
    @update:selected="keepSelected"
  >
    <template #body="cells">
      <slot
        name="row"
        :row="cells.row"
        :selected="cells.selected"
        :open="cells.expand"
        :select="(on: boolean) => (cells.selected = on)"
        :toggle="() => (cells.expand = !cells.expand)"
      />
    </template>
  </q-table>
</template>

<style scoped>
/* On a phone the table scrolls sideways. The buttons of a row stay in sight, on the
   ground Quasar gives a table. */
@media (max-width: 767px) {
  .k-table :deep(tr > :last-child:not(:first-child, [colspan])) {
    position: sticky;
    right: 0;
    background: #fff;
  }
  .body--dark .k-table :deep(tr > :last-child:not(:first-child, [colspan])) {
    background: var(--k-ground);
  }
}
</style>
