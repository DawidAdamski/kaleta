<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Budget variances: this month's categories past their plan. The bar runs full, as
 * artboard `1c` draws it, and only its colour says how far past: expense from 110
 * percent of plan (the API's `severe`), warning below.
 */
import { computed } from 'vue';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText, moneyText } from '../../../money';
import { useSessionStore } from '../../../stores/session';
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
</script>

<template>
  <activity-card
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
      <div v-else class="variance-rows">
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
          <div class="k-mono k-card-subtitle spa-text-small">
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
</style>
