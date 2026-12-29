<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** One side of the balance sheet: its total and its accounts, largest first. */
import { useSlots } from 'vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { accountTypeText, lineText, sheetMoney } from './netWorthText';

type Line = components['schemas']['NetWorthAccountLine'];

defineProps<{
  title: string;
  total: string;
  currency: string;
  lines: readonly Line[];
  /** The liability side writes its figures in the expense colour. */
  owed?: boolean;
}>();
/** With a note under the rows, the last row keeps its rule (3b's liabilities). */
const noted = useSlots().default !== undefined;
</script>

<template>
  <q-card class="k-surface k-card-wide nw-sheet-card" :class="{ 'nw-sheet-card--noted': noted }">
    <div class="nw-card-head">
      <h3 class="k-card-title k-card-title--sm">{{ title }}</h3>
      <span class="k-delta-figure" :class="owed ? 'k-amount--out' : 'k-amount--in'">{{
        sheetMoney(total, currency)
      }}</span>
    </div>
    <div v-if="lines.length === 0" class="k-muted spa-text-body nw-none">
      {{ t('common.none') }}
    </div>
    <div v-else role="table" :aria-label="title">
      <div class="k-sheet-head nw-sheet-head" role="row">
        <span role="columnheader">{{ t('common.account') }}</span>
        <span role="columnheader">{{ t('common.type') }}</span>
        <span role="columnheader">{{ t('common.institution') }}</span>
        <span role="columnheader" class="nw-right">{{ t('common.balance') }}</span>
      </div>
      <div v-for="line in lines" :key="line.id" class="k-sheet-row nw-sheet-row" role="row">
        <span role="cell" class="nw-wrap">{{ line.name }}</span>
        <span role="cell" class="k-muted k-chart-footnote">{{ accountTypeText(line.type) }}</span>
        <span role="cell" class="k-muted nw-wrap">{{ line.institution_name ?? '—' }}</span>
        <!-- An owed amount is written unsigned, as the side's total is, in the expense
             colour: plan spa-insight-wave-b decided (Open questions) that a liability
             reads as the amount owed, where 3b drew a minus. -->
        <span role="cell" class="k-mono nw-right" :class="{ 'k-amount--out': owed }">{{
          lineText(line, currency)
        }}</span>
      </div>
    </div>
    <slot />
  </q-card>
</template>

<style scoped>
.nw-sheet-card {
  border-radius: 12px;
}
.nw-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  /* 3b's 14px less the page's taller title line. */
  margin-bottom: 10px;
}
.nw-card-head h3 {
  margin: 0;
}
/* Artboard `3b` draws 40px rows: 11px of padding round a line box of normal height.
   The page's line box is taller, so the padding gives a pixel back. The columns are
   3b's; a long name or bank keeps clear of the next column by its own padding. */
.nw-sheet-row > :first-child,
.nw-sheet-row > :nth-child(3) {
  padding-right: 12px;
}
.nw-sheet-row {
  padding: 10px 0;
}
.nw-sheet-row:last-child {
  border-bottom: none;
}
.nw-sheet-card--noted .nw-sheet-row:last-child {
  border-bottom: 1px solid var(--k-hairline);
}
.nw-right {
  text-align: right;
}
/* A long name takes a second line, as on the old page, rather than losing its end;
   a word is broken only when it alone is wider than its column. */
.nw-wrap {
  min-width: 0;
  overflow-wrap: break-word;
}
.nw-none {
  padding: 8px 0;
}
/* A phone has room for the name and the figure; the kind and the bank step aside. */
@media (max-width: 599.98px) {
  .nw-sheet-head,
  .nw-sheet-row {
    grid-template-columns: minmax(0, 1fr) auto;
    column-gap: 12px;
  }
  .nw-sheet-head > :nth-child(2),
  .nw-sheet-head > :nth-child(3),
  .nw-sheet-row > :nth-child(2),
  .nw-sheet-row > :nth-child(3) {
    display: none;
  }
}
</style>
