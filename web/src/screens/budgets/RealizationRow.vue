<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * One category of the month: planned, actual, remaining, used, and a pace bar filled
 * to what was spent with a tick where the month stands. Its status word explains the
 * bar on hover; a line under it says what the month's schedule knows.
 */
import { computed } from 'vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { dayMonth, figures, isNegative, percent } from './budgetText';

type Row = components['schemas']['BudgetRealizationRow'];
type Status = components['schemas']['RealizationStatus'];

const props = defineProps<{ row: Row }>();
defineEmits<{ edit: [] }>();

/** The bar's fill and the percentage's colour, by the same status, so they agree. */
const FILL: Readonly<Record<Status, string>> = {
  on_track: 'var(--k-income)',
  warning: 'var(--k-warning)',
  over: 'var(--k-expense)',
};
const TONE: Readonly<Record<Status, string>> = {
  on_track: 'k-amount k-amount--in',
  warning: 'k-amount k-amount--warn',
  over: 'k-amount k-amount--out',
};
const STATUS_KEY = {
  on_track: 'budgets.realization.status_on_track',
  warning: 'budgets.realization.status_warning',
  over: 'budgets.realization.status_over',
} as const;

/** Where a bar ends: a share of its track, never outside it. Spending without a plan is full. */
function within(pct: number | null): string {
  const value = pct === null ? 100 : Math.min(Math.max(pct, 0), 100);
  return `${value.toFixed(2)}%`;
}

/* A bill paid in full on its day is spent as planned, not ahead of the month: the
   server says so with its note, and the bar and the figure go neutral. */
const paidInFull = computed(() => props.row.note?.kind === 'paid_in_full');
const fill = computed(() => (paidInFull.value ? 'var(--k-neutral-bar)' : FILL[props.row.status]));
const tone = computed(() => (paidInFull.value ? 'k-ink-2' : TONE[props.row.status]));

const elapsed = computed(() => props.row.elapsed_pct.toFixed(0));
const hint = computed(
  () =>
    `${t(STATUS_KEY[props.row.status])} · ${t('budgets.realization.elapsed_hint', { pct: elapsed.value })}`,
);
const note = computed(() => {
  const found = props.row.note;
  if (found === null || found === undefined) return null;
  const date = dayMonth(found.date);
  return found.kind === 'paid_in_full'
    ? t('budgets.realization.note_paid_in_full', { date })
    : t('budgets.realization.note_planned_on', { amount: figures(found.amount), date });
});
const editName = computed(() =>
  t('budgets.edit_category_link', { category: props.row.category_name }),
);
</script>

<template>
  <div class="k-realization-row k-realization-body">
    <div class="realization-name">
      <div class="realization-name-line">
        <span class="k-ink spa-strong realization-truncate">{{ row.category_name }}</span>
        <q-btn
          flat
          round
          dense
          size="xs"
          icon="edit"
          class="k-muted realization-edit"
          :aria-label="editName"
          data-edit-plan
          @click="$emit('edit')"
        >
          <q-tooltip>{{ editName }}</q-tooltip>
        </q-btn>
      </div>
      <div v-if="row.parent_name" class="k-realization-note">{{ row.parent_name }}</div>
    </div>
    <span class="k-mono k-ink-2 text-right">{{ figures(row.planned) }}</span>
    <span class="k-mono k-ink spa-strong text-right">{{ figures(row.actual) }}</span>
    <span
      class="k-mono text-right"
      :class="isNegative(row.remaining) ? 'k-amount k-amount--out' : 'k-ink-2'"
    >
      {{ figures(row.remaining) }}
    </span>
    <span class="k-mono text-right" :class="tone">{{ percent(row.used_pct) }}</span>
    <div class="realization-bar">
      <div class="k-pace">
        <div class="k-pace__fill" :style="{ width: within(row.used_pct), background: fill }" />
        <div class="k-pace__tick" :style="{ left: within(row.elapsed_pct) }" />
        <q-tooltip>{{ hint }}</q-tooltip>
      </div>
      <!-- It wraps: a half-shown explanation explains nothing. -->
      <div v-if="note !== null" class="k-realization-note realization-note">{{ note }}</div>
    </div>
  </div>
</template>

<style scoped>
.realization-name {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.realization-name-line {
  display: flex;
  align-items: center;
  gap: 4px;
  min-width: 0;
}
.realization-truncate {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.realization-edit {
  flex-shrink: 0;
  /* The 19px pencil stands in the line without making the row taller than drawn. */
  margin: -2px 0;
}
.realization-bar {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
  padding-left: 22px;
}
</style>
