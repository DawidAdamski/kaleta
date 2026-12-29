<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Top merchants: the payees paid most in the 30 days up to yesterday. A list, not a
 * table, as artboard `1c` sets it, and no currency on each figure.
 */
import { computed } from 'vue';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';
import ActivityCard from './ActivityCard.vue';

defineProps<{ cols: number; rows: number }>();

const answer = useAnswer(() => api.GET('/api/v1/dashboard/top-merchants'));
const merchants = answer.value;
const failed = computed(() => answer.failed.value && merchants.value === null);
</script>

<template>
  <activity-card
    :title="t('dashboard_widgets.top_merchants')"
    :subtitle="t('dashboard_widgets.top_merchants_sub')"
    :loading="merchants === null"
    :failed="failed"
    @retry="answer.reload"
  >
    <template v-if="merchants">
      <div v-if="!merchants.rows.length" class="k-muted spa-text-body">
        {{ t('dashboard_widgets.no_merchants') }}
      </div>
      <div v-else class="merchant-rows">
        <div v-for="row in merchants.rows" :key="row.name" class="merchant-row">
          <span class="k-ink spa-text-cell merchant-name">{{ row.name }}</span>
          <span class="k-mono k-ink spa-text-cell spa-strong">{{ figuresText(row.amount) }}</span>
        </div>
      </div>
    </template>
  </activity-card>
</template>

<style scoped>
.merchant-rows {
  display: flex;
  flex-direction: column;
  margin-top: 2px;
}
.merchant-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 0;
  border-bottom: 1px solid var(--k-hairline);
}
.merchant-row:last-child {
  border-bottom: none;
}
.merchant-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  min-width: 0;
}
</style>
