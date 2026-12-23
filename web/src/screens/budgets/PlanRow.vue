<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * One category of the grid: its plan line, the actual line under it and the reference
 * years under that, as one row that lights up together.
 *
 * The two row actions live in a menu, not a column (artboard `2c` gives that width to
 * the months): a right click anywhere on the row opens it, a long press on touch, and
 * the context-menu key on a focused cell. A keyboard reaches it by Tab as well: a
 * button at the end of the name cell, unseen until it has the focus or the row the
 * pointer, so the grid looks as drawn and no one is left without the actions.
 */
import { computed } from 'vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { whole } from './budgetText';
import PrevDecember from './PrevDecember.vue';

type Row = components['schemas']['BudgetPlanRow'];

const props = defineProps<{ row: Row; year: number; currentMonth: number | null }>();
const emit = defineEmits<{ cell: [month: number]; months: []; yearly: []; clear: [] }>();

/** The Month column: the amount of twelve equal months, `~` when they differ, `—` for none. */
const recurring = computed(() => {
  if (props.row.uniform_monthly !== null && props.row.uniform_monthly !== undefined) {
    return { text: whole(props.row.uniform_monthly), tone: 'k-accent-text' };
  }
  return props.row.has_any_plan
    ? { text: '~', tone: 'k-accent-text' }
    : { text: '—', tone: 'k-muted' };
});

function planTone(cell: Row['months'][number]): string {
  if (cell.is_override) return 'k-accent-text';
  return whole(cell.planned) === '—' ? 'k-muted' : 'k-ink';
}

/** The current month's figures sit on a rounded pill of tint, one per line (KAL-BUD-016). */
function tint(month: number): string {
  return month === props.currentMonth ? 'k-plan-month-now' : '';
}

const actionsName = computed(() => `${t('budget_plan.row_actions')}: ${props.row.name}`);
</script>

<template>
  <div class="k-plan-row">
    <q-menu context-menu touch-position>
      <q-list dense>
        <q-item v-close-popup clickable @click="emit('yearly')">
          <q-item-section>{{ t('budget_plan.set_from_yearly') }}</q-item-section>
        </q-item>
        <q-item v-close-popup clickable @click="emit('clear')">
          <q-item-section>{{ t('budget_plan.clear_all') }}</q-item-section>
        </q-item>
      </q-list>
    </q-menu>
    <div class="plan-line plan-main k-plan-text">
      <span class="plan-name-cell plan-name" :class="row.is_child ? 'k-ink-2' : 'k-ink spa-strong'">
        <q-icon v-if="row.is_child" name="subdirectory_arrow_right" size="15px" class="k-muted" />
        <span class="plan-name-text">{{ row.name }}</span>
        <q-btn
          flat
          round
          dense
          size="sm"
          icon="more_horiz"
          class="k-muted plan-actions"
          :aria-label="actionsName"
        >
          <q-tooltip>{{ t('budget_plan.row_actions') }}</q-tooltip>
          <q-menu>
            <q-list dense>
              <q-item v-close-popup clickable @click="emit('yearly')">
                <q-item-section>{{ t('budget_plan.set_from_yearly') }}</q-item-section>
              </q-item>
              <q-item v-close-popup clickable @click="emit('clear')">
                <q-item-section>{{ t('budget_plan.clear_all') }}</q-item-section>
              </q-item>
            </q-list>
          </q-menu>
        </q-btn>
      </span>
      <span
        class="plan-cell plan-pick k-mono spa-text-small cursor-pointer"
        :class="[recurring.tone, recurring.text === '—' ? '' : 'spa-strong']"
        @click="emit('months')"
      >
        {{ recurring.text }}
      </span>
      <span
        v-for="cell in row.months"
        :key="cell.month"
        class="plan-cell plan-pick k-mono k-plan-cell cursor-pointer"
        :class="planTone(cell)"
        tabindex="-1"
        :data-plan-cell="`${row.category_id}-${cell.month}`"
        @click="emit('cell', cell.month)"
        @keydown.enter="emit('cell', cell.month)"
      >
        <span class="plan-figure" :class="tint(cell.month)">{{ whole(cell.planned) }}</span>
      </span>
      <span
        class="plan-total-cell k-mono"
        :class="whole(row.total_planned) === '—' ? 'k-muted' : 'k-ink spa-strong'"
      >
        {{ whole(row.total_planned) }}
      </span>
    </div>

    <div v-if="row.show_actual_row" class="plan-line plan-sub k-plan-actual k-realization-note">
      <span class="plan-name-cell plan-sub-label">{{ t('budget_plan.actual_row') }}</span>
      <prev-december :amount="row.prev_december_actual" :year="year" />
      <span
        v-for="cell in row.months"
        :key="cell.month"
        class="plan-cell k-mono"
        :class="cell.is_over_budget ? 'k-amount k-amount--out' : 'k-muted'"
      >
        <span class="plan-actual-figure" :class="tint(cell.month)">{{ whole(cell.actual) }}</span>
      </span>
      <span class="plan-total-cell k-mono k-muted">{{ whole(row.total_actual) }}</span>
    </div>

    <div
      v-for="reference in row.references"
      :key="reference.year"
      class="plan-line plan-sub k-plan-ref k-realization-note"
      :data-reference-year="reference.year"
    >
      <span class="plan-name-cell plan-sub-label">
        {{ t('budget_plan.reference_row', { year: reference.year }) }}
      </span>
      <span />
      <span
        v-for="(amount, index) in reference.actuals"
        :key="index"
        class="plan-cell k-mono k-muted"
      >
        {{ whole(amount) }}
      </span>
      <span class="plan-total-cell k-mono k-muted">{{ whole(reference.total) }}</span>
    </div>
  </div>
</template>

<style scoped>
/* 9px above and under the plan line's figures (artboard `2c`), split so that a month
   is a tall click target while its tint stays a pill 2px round the figure. */
.plan-main {
  padding: 2px 0;
}
.plan-pick {
  padding: 7px 0;
}
.plan-figure {
  display: block;
  padding: 2px 0;
}
/* The actual line's pill does not add to the line: it overlaps the 9px under it. */
.plan-actual-figure {
  display: block;
  padding: 2px 0;
  margin: -2px 0;
}
/* The actual and reference lines sit tight under the plan line, 9px over the rule. */
.plan-sub {
  padding: 0 0 9px;
}
.plan-sub-label {
  font-style: italic;
  color: var(--k-muted-strong);
}
.plan-name {
  position: relative;
  display: flex;
  align-items: center;
  gap: 4px;
}
.plan-name-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
/* At the end of the name cell, over the name's tail, only while it is wanted. */
.plan-actions {
  position: absolute;
  right: 2px;
  opacity: 0;
}
.plan-actions:focus-visible,
.plan-actions:focus-within,
.k-plan-row:hover .plan-actions,
.plan-actions[aria-expanded='true'] {
  opacity: 1;
  background: var(--k-surface);
}
</style>
