<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The annual grid: a header, a category per row (its plan, its spending and the
 * reference years under it), and the months added up at the foot. Twelve month
 * columns cannot reflow, so the grid scrolls sideways below its minimum width.
 */
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { monthShort, MONTHS, whole } from './budgetText';
import PlanRow from './PlanRow.vue';
import PrevDecember from './PrevDecember.vue';

type Row = components['schemas']['BudgetPlanRow'];

const props = defineProps<{ grid: components['schemas']['BudgetPlanResponse'] }>();
defineEmits<{
  cell: [row: Row, month: number];
  months: [row: Row];
  yearly: [row: Row];
  clear: [row: Row];
}>();

/** A month's actual total: terracotta above its plan (the API says which), a dash muted. */
function actualTone(total: string, index: number): string {
  if (whole(total) === '—') return 'k-muted';
  return props.grid.month_over_totals[index] === true ? 'k-amount--out' : '';
}
</script>

<template>
  <div class="k-plan-grid plan-scroll">
    <div class="plan-inner">
      <div class="plan-line plan-head-line k-plan-head">
        <span class="plan-name-cell">{{ t('common.category') }}</span>
        <span class="plan-cell">{{ t('common.month') }}</span>
        <!-- The month I am in: its name in ink, on the tint its cells carry (KAL-BUD-016). -->
        <span
          v-for="month in MONTHS"
          :key="month"
          class="plan-cell"
          :class="{ 'k-ink': month === grid.current_month }"
        >
          <span :class="{ 'plan-pill k-plan-month-now': month === grid.current_month }">
            {{ monthShort(month) }}
          </span>
        </span>
        <span class="plan-total-cell plan-nowrap">{{ t('budget_plan.year_total') }}</span>
      </div>

      <plan-row
        v-for="row in grid.rows"
        :key="row.category_id"
        :row="row"
        :year="grid.edit_year"
        :current-month="grid.current_month ?? null"
        @cell="(month) => $emit('cell', row, month)"
        @months="$emit('months', row)"
        @yearly="$emit('yearly', row)"
        @clear="$emit('clear', row)"
      />

      <div class="plan-line plan-total-line k-plan-total k-ink">
        <span class="plan-name-cell">{{ t('budget_plan.planned') }}</span>
        <span />
        <span
          v-for="(total, index) in grid.month_planned_totals"
          :key="index"
          class="plan-cell k-mono"
          :class="{ 'k-muted': whole(total) === '—' }"
        >
          {{ whole(total) }}
        </span>
        <span class="plan-total-cell k-mono">{{ whole(grid.grand_planned) }}</span>
      </div>
      <div class="plan-line plan-actual-total-line k-plan-actual-total">
        <span class="plan-name-cell">{{ t('budget_plan.actual') }}</span>
        <prev-december :amount="grid.prev_december_actual_total" :year="grid.edit_year" />
        <span
          v-for="(total, index) in grid.month_actual_totals"
          :key="index"
          class="plan-cell k-mono"
          :class="actualTone(total, index)"
        >
          {{ whole(total) }}
        </span>
        <span class="plan-total-cell k-mono">{{ whole(grid.grand_actual) }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.plan-scroll {
  width: 100%;
  overflow-x: auto;
}
/* The paper is the table: a strong rule above the header and under the totals. */
.plan-inner {
  min-width: 1020px;
  width: 100%;
  border-top: 1px solid var(--k-border-strong);
  border-bottom: 1px solid var(--k-border-strong);
}
/* Artboard `2c`'s tracks: the name, the Month column, twelve months and the year. */
.plan-scroll :deep(.plan-line) {
  display: grid;
  grid-template-columns: 186px 62px repeat(12, minmax(0, 1fr)) 96px;
  align-items: center;
}
.plan-scroll :deep(.plan-name-cell) {
  padding-left: 4px;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.plan-scroll :deep(.plan-cell) {
  min-width: 0;
  text-align: center;
}
.plan-scroll :deep(.plan-total-cell) {
  padding-right: 4px;
  text-align: right;
}
.plan-head-line {
  padding: 10px 0;
}
.plan-total-line {
  padding: 12px 0;
}
.plan-actual-total-line {
  padding: 0 0 12px;
}
.plan-nowrap {
  white-space: nowrap;
}
/* The header's tint is a pill round the name, as the plan line's is round its figure;
   the negative margin keeps the header as tall as the artboard draws it. */
.plan-pill {
  display: block;
  padding: 2px 0;
  margin: -2px 0;
}
</style>
