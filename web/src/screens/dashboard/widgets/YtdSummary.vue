<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** This year so far: income, expenses, net and the savings rate (`GET /reports/ytd`). */
import { computed } from 'vue';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import { t } from '../../../i18n';
import { moneyText } from '../../../money';
import { useSessionStore } from '../../../stores/session';
import SectionCard from '../money/SectionCard.vue';
import { rateText } from '../../reports/rates';

defineProps<{ cols: number; rows: number }>();

const session = useSessionStore();
const currency = computed(() => session.session?.currency ?? 'PLN');
const { value: ytd, failed, reload } = useAnswer(() => api.GET('/api/v1/reports/ytd'));

const stats = computed(() => {
  const y = ytd.value;
  if (y === null) return [];
  return [
    {
      key: 'in',
      label: t('reports_lib.ytd_income'),
      text: moneyText(y.income, currency.value),
      tone: 'k-amount k-amount--in',
    },
    {
      key: 'out',
      label: t('reports_lib.ytd_expenses'),
      text: moneyText(y.expenses, currency.value),
      tone: 'k-amount k-amount--out',
    },
    {
      key: 'net',
      label: t('reports_lib.ytd_net'),
      text: moneyText(y.net, currency.value),
      tone: 'k-ink',
    },
    {
      key: 'rate',
      label: t('reports_lib.savings_rate'),
      text: rateText(y.savings_rate_pct),
      tone: 'k-ink',
    },
  ];
});
</script>

<template>
  <section-card
    :title="t('dashboard_widgets.ytd_summary')"
    :subtitle="t('dashboard_widgets.ytd_summary_sub')"
    :ready="ytd !== null"
    :failed="failed"
    @retry="reload"
  >
    <div class="ytd-stats">
      <div v-for="stat in stats" :key="stat.key" class="ytd-stat">
        <div class="k-card-subtitle">{{ stat.label }}</div>
        <div class="k-dash-mini-figure" :class="stat.tone">{{ stat.text }}</div>
      </div>
    </div>
  </section-card>
</template>

<style scoped>
.ytd-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  margin-top: 4px;
}
.ytd-stat {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 112px;
}
</style>
