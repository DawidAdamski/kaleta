<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The phone's Watch band: four slow figures in plain type, not cards. The 30-day
 * balance comes from its own request (`/dashboard/prediction`), so the forecast
 * behind it holds up neither the other three figures nor anything else.
 */
import { computed } from 'vue';
import { api } from '../../api/client';
import { useAnswer } from '../../api/list';
import { t } from '../../i18n';
import { useSessionStore } from '../../stores/session';
import { watchMoney, watchMonths, watchRate } from './dashboardText';

const session = useSessionStore();
const currency = computed(() => session.session?.currency ?? 'PLN');
const watch = useAnswer(() =>
  api.GET('/api/v1/dashboard/watch', { params: { query: { currency: currency.value } } }),
);
const prediction = useAnswer(() => api.GET('/api/v1/dashboard/prediction'));

const figures = computed(() => {
  const answer = watch.value.value;
  if (answer === null) return null;
  return [
    {
      key: 'net_worth',
      label: t('dashboard_widgets.net_worth'),
      value: watchMoney(answer.net_worth),
    },
    {
      key: 'savings_rate',
      label: t('dashboard.watch_savings_rate'),
      value: watchRate(answer.savings_rate_pct),
    },
    {
      key: 'balance_30',
      label: t('dashboard.balance_30'),
      value: watchMoney(prediction.value.value?.balance_30d ?? null),
    },
    {
      key: 'safety_cover',
      label: t('dashboard.watch_safety_cover'),
      value: watchMonths(answer.emergency_cover_months),
    },
  ];
});
</script>

<template>
  <div v-if="figures === null && watch.failed.value" class="watch-failed spa-text-body k-muted">
    {{ t('common.load_failed') }}
    <q-btn
      flat
      dense
      no-caps
      color="primary"
      :label="t('common.try_again')"
      @click="watch.reload"
    />
  </div>
  <div v-else-if="figures === null" class="watch-grid" data-watch-loading>
    <div v-for="n in 4" :key="n" class="watch-figure">
      <q-skeleton type="text" width="60%" />
      <q-skeleton type="text" width="80%" />
    </div>
  </div>
  <div v-else class="watch-grid">
    <div v-for="figure in figures" :key="figure.key" class="watch-figure" :data-watch="figure.key">
      <span class="k-watch-label">{{ figure.label }}</span>
      <span class="k-watch-figure">{{ figure.value }}</span>
    </div>
  </div>
</template>

<style scoped>
.watch-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px 24px;
  width: 100%;
}
.watch-figure {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.watch-failed {
  display: flex;
  align-items: center;
  gap: 8px;
}
</style>
