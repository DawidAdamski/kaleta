<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** A range's budget against its spending: a bar per category, and the same as a table. */
import { defineAsyncComponent } from 'vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { moneyText } from '../../money';

defineProps<{ summary: components['schemas']['BudgetSummaryResponse'] | null }>();

/** The chart library loads with the first chart, not with the page. */
const BudgetChart = defineAsyncComponent(() => import('./BudgetChart.vue'));
</script>

<template>
  <div v-if="summary !== null" class="overview">
    <div class="k-surface overview-card">
      <template v-if="summary.categories.length">
        <h3 class="k-heading spa-text-heading overview-heading">{{ t('budgets.vs_actual') }}</h3>
        <budget-chart :rows="summary.categories" />
      </template>
      <div v-else class="k-muted spa-text-body overview-empty">{{ t('budgets.no_budgets') }}</div>
    </div>
    <div v-if="summary.categories.length" class="k-surface overview-card">
      <h3 class="k-heading spa-text-heading overview-heading">{{ t('common.description') }}</h3>
      <q-markup-table flat dense class="k-table overview-table" separator="horizontal">
        <thead>
          <tr>
            <th class="text-left">{{ t('common.category') }}</th>
            <th class="text-right">{{ t('budgets.budgeted') }}</th>
            <th class="text-right">{{ t('budgets.actual') }}</th>
            <th class="text-right">{{ t('budgets.remaining') }}</th>
            <th class="text-right">{{ t('budgets.used_pct') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in summary.categories" :key="row.category_id">
            <td class="text-left">{{ row.category_name }}</td>
            <td class="text-right">{{ moneyText(row.budget_amount, 'zł') }}</td>
            <td class="text-right">{{ moneyText(row.actual_amount, 'zł') }}</td>
            <td class="text-right">{{ moneyText(row.remaining, 'zł') }}</td>
            <td class="text-right">
              <span :class="row.over_budget ? 'k-amount--out' : 'k-amount--in'">
                {{ row.percent_used.toFixed(1) }}%
              </span>
            </td>
          </tr>
        </tbody>
      </q-markup-table>
    </div>
  </div>
</template>

<style scoped>
.overview {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.overview-card {
  padding: 20px 24px;
  border-radius: 12px;
}
.overview-heading {
  margin: 0 0 16px;
}
.overview-empty {
  padding: 16px 0;
}
.overview-table {
  background: transparent;
}
</style>
