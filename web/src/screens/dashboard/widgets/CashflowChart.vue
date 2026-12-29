<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Six months of income and spending as bars, with the net as a line (artboard `1c`).
 * On a phone (artboard `1f`) a 120px sketch on the ground under the Month band's
 * figures: bars only, the month in progress named in ink.
 */
import { computed } from 'vue';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import EChart from '../../../components/EChart.vue';
import type { ChartColours } from '../../../components/charts';
import { t } from '../../../i18n';
import WidgetState from '../money/WidgetState.vue';
import { cashflowOption } from '../money/moneyCharts';
import { useNarrow } from '../narrow';

defineProps<{ cols: number; rows: number }>();

const narrow = useNarrow();
const {
  value: months,
  failed,
  reload,
} = useAnswer(() => api.GET('/api/v1/reports/cashflow', { params: { query: { months: 6 } } }));
const build = computed(() => {
  const data = months.value ?? [];
  const isNarrow = narrow.value;
  return (colours: ChartColours) => cashflowOption(data, colours, isNarrow);
});
</script>

<template>
  <div v-if="narrow" class="cashflow-ground">
    <widget-state v-if="months === null" :failed="failed" @retry="reload" />
    <e-chart v-else :build="build" :name="t('dashboard.cashflow_chart')" />
  </div>
  <q-card v-else class="k-surface k-dash-card dash-card dash-card--flush">
    <div class="cashflow-head">
      <div class="k-card-title">{{ t('dashboard.cashflow_chart') }}</div>
      <div class="k-card-subtitle cashflow-keys">
        <span class="cashflow-key">
          <span class="k-legend-dot cashflow-key--in" />{{ t('common.income') }}
        </span>
        <span class="cashflow-key">
          <span class="k-legend-dot cashflow-key--out" />{{ t('common.expense') }}
        </span>
        <span class="cashflow-key">
          <span class="k-legend-line cashflow-key--net" />{{ t('dashboard.net') }}
        </span>
      </div>
    </div>
    <widget-state v-if="months === null" :failed="failed" @retry="reload" />
    <div v-else class="cashflow-chart">
      <e-chart :build="build" :name="t('dashboard.cashflow_chart')" />
    </div>
  </q-card>
</template>

<style scoped src="../money/money.css"></style>
<style scoped>
.cashflow-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 18px;
}
.cashflow-keys {
  display: flex;
  align-items: center;
  gap: 16px;
  white-space: nowrap;
}
.cashflow-key {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.cashflow-key--in {
  background: var(--k-income);
}
.cashflow-key--out {
  background: var(--k-expense);
}
.cashflow-key--net {
  background: var(--k-accent-light);
}
.cashflow-chart {
  height: 240px;
}
.cashflow-ground {
  width: 100%;
  height: 120px;
}
</style>
