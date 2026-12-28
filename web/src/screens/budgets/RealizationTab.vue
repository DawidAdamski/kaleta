<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * One month's plan against its spending (artboard `2b`): four figures, then a row per
 * category with its pace bar, then the same four figures as the Total row. The sums
 * and every status come from the API.
 */
import { computed } from 'vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { figures, isNegative, percent, percentCard } from './budgetText';
import RealizationRow from './RealizationRow.vue';
import type { Grouping } from './TabControls.vue';

type Row = components['schemas']['BudgetRealizationRow'];

const props = defineProps<{
  realization: components['schemas']['BudgetRealizationResponse'];
  grouping: Grouping;
}>();
defineEmits<{ edit: [categoryId: number]; create: [] }>();

const rows = computed(() => props.realization.categories);
const totals = computed(() => props.realization.totals);
const elapsed = computed(() => (rows.value[0]?.elapsed_pct ?? 0).toFixed(0));
const short = computed(() => isNegative(totals.value.remaining));

/** Rows under their parent's name, or their own when they have none, in the API's order. */
const groups = computed(() => {
  const byName = new Map<string, Row[]>();
  for (const row of rows.value) {
    const name = row.parent_name ?? row.category_name;
    byName.set(name, [...(byName.get(name) ?? []), row]);
  }
  return [...byName.entries()];
});

const stats = computed(() => [
  {
    label: t('budgets.realization.col_planned'),
    figure: figures(totals.value.planned),
    tone: 'k-ink',
  },
  {
    label: t('budgets.realization.col_actual'),
    figure: figures(totals.value.actual),
    tone: 'k-ink',
  },
  {
    label: t('budgets.realization.col_remaining'),
    figure: figures(totals.value.remaining),
    tone: short.value ? 'k-amount k-amount--out' : 'k-amount k-amount--in',
  },
  {
    label: t('budgets.realization.used_of_over', {
      over: totals.value.over,
      total: totals.value.rows,
    }),
    figure: percentCard(totals.value.used_pct),
    tone: totals.value.over ? 'k-amount k-amount--out' : 'k-ink',
  },
]);
</script>

<template>
  <div v-if="rows.length === 0" class="k-surface realization-empty">
    <div class="k-muted spa-text-body">{{ t('budgets.realization.no_rows') }}</div>
    <q-btn
      color="primary"
      unelevated
      icon="add"
      :label="t('budgets.realization.create_budget')"
      @click="$emit('create')"
    />
  </div>
  <div v-else class="realization">
    <div class="k-budget-stats realization-stats">
      <div v-for="stat in stats" :key="stat.label" class="k-stat-card">
        <div class="k-eyebrow">{{ stat.label }}</div>
        <div class="k-stat-figure" :class="stat.tone">{{ stat.figure }}</div>
      </div>
    </div>

    <div class="k-realization realization-scroll">
      <div class="realization-table">
        <div class="k-realization-row k-realization-head">
          <span>{{ t('budgets.realization.col_category') }}</span>
          <span class="text-right">{{ t('budgets.realization.col_planned') }}</span>
          <span class="text-right">{{ t('budgets.realization.col_actual') }}</span>
          <span class="text-right">{{ t('budgets.realization.col_remaining') }}</span>
          <span class="text-right">{{ t('budgets.realization.col_used_pct') }}</span>
          <span class="realization-pace">
            {{ t('budgets.realization.col_pace_vs', { pct: elapsed }) }}
          </span>
        </div>
        <template v-if="grouping === 'flat'">
          <realization-row
            v-for="row in rows"
            :key="row.category_id"
            :row="row"
            @edit="$emit('edit', row.category_id)"
          />
        </template>
        <template v-for="[name, members] in groups" v-else :key="name">
          <!-- A rule with nothing behind it: the parent names the rows under it. -->
          <div class="k-realization-group realization-group">
            <q-icon name="folder" size="xs" class="k-muted" />
            <span class="k-muted k-eyebrow">{{ name }}</span>
          </div>
          <realization-row
            v-for="row in members"
            :key="row.category_id"
            :row="row"
            @edit="$emit('edit', row.category_id)"
          />
        </template>
        <div class="k-realization-row k-realization-total">
          <span>{{ t('budgets.realization.total') }}</span>
          <span class="k-mono text-right">{{ figures(totals.planned) }}</span>
          <span class="k-mono text-right">{{ figures(totals.actual) }}</span>
          <span class="text-right k-amount" :class="short ? 'k-amount--out' : 'k-amount--in'">
            {{ figures(totals.remaining) }}
          </span>
          <span class="k-mono text-right">{{ percent(totals.used_pct) }}</span>
          <span />
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.realization {
  display: flex;
  flex-direction: column;
  gap: 22px;
}
.realization-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 20px;
}
/* Four across, and two by two on a phone, where four would cut every figure. */
.realization-stats > .k-stat-card {
  min-width: 150px;
}
/* Six columns cannot become one: below their width the card scrolls sideways. */
.realization-scroll {
  overflow-x: auto;
}
.realization-table {
  min-width: 760px;
}
.realization-pace {
  padding-left: 22px;
}
.realization-group {
  display: flex;
  align-items: center;
  gap: 8px;
}
.realization-empty {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 16px;
  padding: 24px;
  border-radius: 12px;
}
</style>
