<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Net worth at the end of each of the last twelve months, in the member's currency. */
import { computed } from 'vue';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import EChart from '../../../components/EChart.vue';
import type { ChartColours } from '../../../components/charts';
import { t } from '../../../i18n';
import { useSessionStore } from '../../../stores/session';
import SectionCard from '../money/SectionCard.vue';
import { netWorthTrendOption } from '../money/moneyCharts';

defineProps<{ cols: number; rows: number }>();

const session = useSessionStore();
const currency = computed(() => session.session?.currency ?? 'PLN');
const {
  value: trend,
  failed,
  reload,
} = useAnswer(() =>
  api.GET('/api/v1/dashboard/net-worth-trend', {
    params: { query: { currency: currency.value } },
  }),
);
const build = computed(() => {
  const history = trend.value?.history ?? [];
  const unit = trend.value?.default_currency ?? currency.value;
  return (colours: ChartColours) => netWorthTrendOption(history, unit, colours);
});
</script>

<template>
  <section-card
    :title="t('dashboard_widgets.net_worth_trend')"
    :subtitle="t('dashboard_widgets.net_worth_trend_sub')"
    :ready="trend !== null"
    :failed="failed"
    @retry="reload"
  >
    <div v-if="trend !== null && trend.history.length === 0" class="k-muted spa-text-body">
      {{ t('dashboard_widgets.no_history') }}
    </div>
    <div v-else class="trend-chart">
      <e-chart :build="build" :name="t('dashboard_widgets.net_worth_trend')" />
    </div>
  </section-card>
</template>

<style scoped>
.trend-chart {
  height: 256px;
}
</style>
