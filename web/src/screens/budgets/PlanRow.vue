<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * One category of the grid: its plan line, the actual line under it and the reference
 * years under that, as one row that lights up together. The two row actions open from
 * a right click anywhere on it, and from its own button, for touch.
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
    <div class="plan-line spa-text-small">
      <span class="plan-name-cell plan-name" :class="row.is_child ? 'k-muted' : 'k-ink spa-strong'">
        <q-icon v-if="row.is_child" name="subdirectory_arrow_right" class="k-muted plan-child" />
        <span class="plan-name-text">{{ row.name }}</span>
      </span>
      <span
        class="plan-cell k-mono spa-strong cursor-pointer"
        :class="recurring.tone"
        @click="emit('months')"
      >
        {{ recurring.text }}
      </span>
      <span
        v-for="cell in row.months"
        :key="cell.month"
        class="plan-cell k-mono k-plan-cell cursor-pointer"
        :class="[planTone(cell), tint(cell.month)]"
        tabindex="-1"
        :data-plan-cell="`${row.category_id}-${cell.month}`"
        @click="emit('cell', cell.month)"
        @keydown.enter="emit('cell', cell.month)"
      >
        {{ whole(cell.planned) }}
      </span>
      <span class="plan-total-cell k-mono k-ink spa-strong">{{ whole(row.total_planned) }}</span>
      <span class="plan-action-cell">
        <q-btn
          flat
          round
          dense
          size="sm"
          color="grey-7"
          icon="more_horiz"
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
    </div>

    <div v-if="row.show_actual_row" class="plan-line k-plan-actual k-realization-note">
      <span class="plan-name-cell plan-sub k-muted">{{ t('budget_plan.actual_row') }}</span>
      <prev-december class="plan-sub" :amount="row.prev_december_actual" :year="year" />
      <span
        v-for="cell in row.months"
        :key="cell.month"
        class="plan-cell plan-sub k-mono"
        :class="[cell.is_over_budget ? 'k-amount k-amount--out' : 'k-muted', tint(cell.month)]"
      >
        {{ whole(cell.actual) }}
      </span>
      <span class="plan-total-cell plan-sub k-mono k-muted">{{ whole(row.total_actual) }}</span>
      <span />
    </div>

    <div
      v-for="reference in row.references"
      :key="reference.year"
      class="plan-line k-plan-ref k-realization-note"
      :data-reference-year="reference.year"
    >
      <span class="plan-name-cell plan-sub plan-italic k-muted">
        {{ t('budget_plan.reference_row', { year: reference.year }) }}
      </span>
      <span />
      <span
        v-for="(amount, index) in reference.actuals"
        :key="index"
        class="plan-cell plan-sub k-mono k-muted"
      >
        {{ whole(amount) }}
      </span>
      <span class="plan-total-cell plan-sub k-mono k-muted">{{ whole(reference.total) }}</span>
      <span />
    </div>
  </div>
</template>

<style scoped>
.plan-name {
  display: flex;
  align-items: center;
  gap: 4px;
}
.plan-name-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.plan-child {
  flex-shrink: 0;
  margin-left: 8px;
}
/* The actual and reference lines sit tight under the plan line, in the quiet type of a
   note (the theme's 10.5px): a figure as large as the plan's would not fit the slot. */
.plan-line.k-plan-actual > .plan-sub,
.plan-line.k-plan-ref > .plan-sub {
  padding-top: 0;
  padding-bottom: 0;
}
.plan-italic {
  font-style: italic;
}
</style>
