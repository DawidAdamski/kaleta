<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Budget variances: this month's categories past their plan. The bar runs full, as
 * artboard `1c` draws it, and only its colour says how far past: expense from 110
 * percent of plan (the API's `severe`), warning below.
 *
 * On a phone (artboard `1f`, KAL-DSH-032) the card is shorter: its title counts the
 * budgets past their plan, and a row is the category, its percentage and a thin bar.
 * Its rows are `spa-text-small`, 12px, where `1f` draws 12.5px: the type scale steps
 * from 12 to 13.5 and has no 12.5.
 */
import { computed } from 'vue';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText, moneyText } from '../../../money';
import { useSessionStore } from '../../../stores/session';
import { useNarrow } from '../narrow';
import ActivityCard from './ActivityCard.vue';

type Severity = components['schemas']['VarianceSeverity'];

defineProps<{ cols: number; rows: number }>();

const TONE: Readonly<Record<Severity, string>> = {
  severe: 'k-amount--out',
  warning: 'k-amount--warn',
};
const FILL: Readonly<Record<Severity, string>> = {
  severe: 'var(--k-expense)',
  warning: 'var(--k-warning)',
};

const { currency } = useSessionStore().current();
const answer = useAnswer(() => api.GET('/api/v1/dashboard/budget-variance'));
const month = answer.value;
const failed = computed(() => answer.failed.value && month.value === null);
const narrow = useNarrow();
</script>

<template>
  <q-card
    v-if="narrow && month !== null && month.rows.length"
    flat
    class="k-surface k-dash-card budgets-phone"
  >
    <div class="k-ink spa-text-body spa-strong budgets-phone-title">
      {{
        t('dashboard_widgets.budgets_over', { over: month.over_count, total: month.budgeted_count })
      }}
    </div>
    <div class="budgets-phone-rows">
      <div v-for="row in month.rows" :key="row.category_id ?? -1">
        <div class="variance-head budgets-phone-head">
          <span class="k-ink spa-text-small variance-name">{{ row.category }}</span>
          <span class="k-mono k-amount spa-text-small" :class="TONE[row.severity]">
            {{ row.spent_pct }}%
          </span>
        </div>
        <div class="k-pace k-pace--row budgets-phone-bar">
          <div class="k-pace__fill variance-fill" :style="{ background: FILL[row.severity] }" />
        </div>
      </div>
    </div>
  </q-card>
  <activity-card
    v-else
    :title="t('dashboard_widgets.budget_variance_month')"
    :subtitle="t('dashboard_widgets.budget_variance_sub')"
    :loading="month === null"
    :failed="failed"
    @retry="answer.reload"
  >
    <template v-if="month">
      <div v-if="!month.has_budgets" class="k-muted spa-text-body">
        {{ t('dashboard_widgets.no_budgets') }}
      </div>
      <div v-else-if="!month.rows.length" class="text-positive spa-text-body spa-strong">
        {{ t('dashboard_widgets.all_on_track') }}
      </div>
      <div v-else class="variance-rows k-dash-tight">
        <div v-for="row in month.rows" :key="row.category_id ?? -1" class="variance-row">
          <div class="variance-head">
            <span class="k-ink spa-text-cell variance-name">{{ row.category }}</span>
            <span class="k-mono k-amount spa-text-cell" :class="TONE[row.severity]">
              +{{ figuresText(row.overspend) }}
            </span>
          </div>
          <div class="k-pace k-pace--row variance-bar">
            <div class="k-pace__fill variance-fill" :style="{ background: FILL[row.severity] }" />
          </div>
          <div class="k-mono k-card-caption variance-caption">
            {{ moneyText(row.actual, currency) }} / {{ moneyText(row.planned, currency) }} ·
            {{ row.spent_pct }}%
          </div>
        </div>
      </div>
    </template>
  </activity-card>
</template>

<style scoped>
.variance-rows {
  display: flex;
  flex-direction: column;
  gap: 16px;
  margin-top: 4px;
}
.variance-row {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.variance-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
}
.variance-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  min-width: 0;
}
.variance-bar {
  width: 100%;
}
.variance-fill {
  width: 100%;
}
/* 5px under the bar (`1c`), one less than the row's gap. */
.variance-caption {
  margin-top: -1px;
}
/* 22px under the chart above it, as `1f` sets the card: the band's 16 and 6 more. */
.budgets-phone {
  width: 100%;
  margin-top: 6px;
}
.budgets-phone-title {
  margin-bottom: 12px;
}
.budgets-phone-rows {
  display: flex;
  flex-direction: column;
  gap: 11px;
}
.budgets-phone-head {
  margin-bottom: 5px;
}
.budgets-phone-bar {
  width: 100%;
  height: 5px;
}
</style>
