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

defineProps<{ grid: components['schemas']['BudgetPlanResponse'] }>();
defineEmits<{
  cell: [row: Row, month: number];
  months: [row: Row];
  yearly: [row: Row];
  clear: [row: Row];
}>();
</script>

<template>
  <div class="k-plan-grid plan-scroll">
    <div class="plan-inner">
      <div class="plan-line k-plan-head k-eyebrow">
        <span class="plan-name-cell">{{ t('common.category') }}</span>
        <span class="plan-cell">{{ t('common.month') }}</span>
        <span
          v-for="month in MONTHS"
          :key="month"
          class="plan-cell"
          :class="{ 'k-plan-month-now': month === grid.current_month }"
        >
          {{ monthShort(month) }}
        </span>
        <span class="plan-total-cell plan-nowrap">{{ t('budget_plan.year_total') }}</span>
        <span class="plan-action-cell">
          <q-icon
            name="more_horiz"
            size="16px"
            role="img"
            :aria-label="t('budget_plan.row_actions_hint')"
          >
            <q-tooltip>{{ t('budget_plan.row_actions_hint') }}</q-tooltip>
          </q-icon>
        </span>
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

      <div class="plan-line k-plan-total k-ink spa-strong spa-text-small">
        <span class="plan-name-cell">{{ t('budget_plan.planned') }}</span>
        <span />
        <span
          v-for="(total, index) in grid.month_planned_totals"
          :key="index"
          class="plan-cell k-mono"
          :class="{ 'k-plan-month-now': index + 1 === grid.current_month }"
        >
          {{ whole(total) }}
        </span>
        <span class="plan-total-cell k-mono">{{ whole(grid.grand_planned) }}</span>
        <span />
      </div>
      <div class="plan-line k-muted spa-text-small">
        <span class="plan-name-cell">{{ t('budget_plan.actual') }}</span>
        <prev-december :amount="grid.prev_december_actual_total" :year="grid.edit_year" />
        <span
          v-for="(total, index) in grid.month_actual_totals"
          :key="index"
          class="plan-cell k-mono"
          :class="{ 'k-plan-month-now': index + 1 === grid.current_month }"
        >
          {{ whole(total) }}
        </span>
        <span class="plan-total-cell k-mono">{{ whole(grid.grand_actual) }}</span>
        <span />
      </div>
    </div>
  </div>
</template>

<style scoped>
.plan-scroll {
  width: 100%;
  overflow-x: auto;
}
.plan-inner {
  min-width: 1020px;
  width: 100%;
}
/* The tracks of the old grid: 175 82, twelve months from 52px, 90 76. */
.plan-scroll :deep(.plan-line) {
  display: grid;
  grid-template-columns: 175px 82px repeat(12, minmax(52px, 1fr)) 90px 76px;
  align-items: center;
}
.plan-scroll :deep(.plan-name-cell) {
  padding: 9px 12px;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.plan-scroll :deep(.plan-cell) {
  padding: 9px 4px;
  text-align: center;
}
.plan-scroll :deep(.plan-total-cell) {
  padding: 9px 12px;
  text-align: right;
}
.plan-scroll :deep(.plan-action-cell) {
  display: flex;
  align-items: center;
  justify-content: center;
}
.plan-nowrap {
  white-space: nowrap;
}
</style>
