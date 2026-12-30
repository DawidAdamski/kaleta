<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Largest expenses: the five largest of the last 30 days, named by their description. */
import { computed } from 'vue';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import { t } from '../../../i18n';
import { moneyText } from '../../../money';
import { useSessionStore } from '../../../stores/session';
import ActivityCard from './ActivityCard.vue';

defineProps<{ cols: number; rows: number }>();

const { currency } = useSessionStore().current();
const answer = useAnswer(() => api.GET('/api/v1/dashboard/largest-expenses'));
const largest = answer.value;
const failed = computed(() => answer.failed.value && largest.value === null);
</script>

<template>
  <activity-card
    :title="t('dashboard_widgets.largest_transactions')"
    :subtitle="t('dashboard_widgets.largest_transactions_sub')"
    :loading="largest === null"
    :failed="failed"
    @retry="answer.reload"
  >
    <template v-if="largest">
      <div v-if="!largest.rows.length" class="k-muted spa-text-body">
        {{ t('dashboard_widgets.no_transactions') }}
      </div>
      <div v-else class="largest-rows">
        <div v-for="row in largest.rows" :key="row.id" class="largest-row">
          <div class="largest-text">
            <div class="spa-text-body largest-line">{{ row.label }}</div>
            <div class="k-muted spa-text-small largest-line">
              {{ row.date }} · {{ row.category }}
            </div>
          </div>
          <span class="k-amount k-amount--out spa-text-body spa-strong largest-amount">
            {{ moneyText(row.amount, currency) }}
          </span>
        </div>
      </div>
    </template>
  </activity-card>
</template>

<style scoped>
.largest-rows {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-top: 4px;
}
.largest-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.largest-text {
  min-width: 0;
}
.largest-line {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.largest-amount {
  flex: none;
}
</style>
