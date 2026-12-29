<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** The savings rate of the last six months, as a line; a month without income is a gap. */
import { computed } from 'vue';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import EChart from '../../../components/EChart.vue';
import type { ChartColours } from '../../../components/charts';
import { t } from '../../../i18n';
import SectionCard from '../money/SectionCard.vue';
import { savingsRateOption } from '../money/moneyCharts';

defineProps<{ cols: number; rows: number }>();

const {
  value: rates,
  failed,
  reload,
} = useAnswer(() => api.GET('/api/v1/reports/savings-rate', { params: { query: { months: 6 } } }));
const build = computed(() => {
  const months = rates.value?.months ?? [];
  return (colours: ChartColours) => savingsRateOption(months, colours);
});
</script>

<template>
  <section-card
    :title="t('dashboard_widgets.savings_rate_trend')"
    :subtitle="t('dashboard_widgets.savings_rate_sub')"
    :ready="rates !== null"
    :failed="failed"
    @retry="reload"
  >
    <div class="trend-chart">
      <e-chart :build="build" :name="t('dashboard_widgets.savings_rate_trend')" />
    </div>
  </section-card>
</template>

<style scoped>
.trend-chart {
  height: 224px;
}
</style>
