<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * How much of each credit card's limit is used, with a bar coloured by the API's level:
 * under 30% good, from 30% a warning, from 70% bad (`GET /credit/cards`).
 */
import { api } from '../../../api/client';
import { useList } from '../../../api/list';
import { t } from '../../../i18n';
import SectionCard from '../money/SectionCard.vue';
import { barValue, LEVEL_COLOR, percentText } from '../../credit/creditText';

defineProps<{ cols: number; rows: number }>();

const { items: cards, failed, reload } = useList(() => api.GET('/api/v1/credit/cards'));
</script>

<template>
  <section-card
    :title="t('dashboard_widgets.credit_utilization')"
    :subtitle="t('dashboard_widgets.credit_utilization_sub')"
    :ready="cards !== null"
    :failed="failed"
    @retry="reload"
  >
    <div v-if="cards !== null && cards.length === 0" class="k-muted spa-text-body credit-empty">
      {{ t('dashboard_widgets.credit_utilization_empty') }}
    </div>
    <div v-for="card in cards ?? []" v-else :key="card.id" class="credit-card">
      <div class="credit-row">
        <span class="spa-text-body spa-strong credit-name">{{ card.account_name }}</span>
        <span
          class="spa-text-body spa-strong credit-pct"
          :class="`text-${LEVEL_COLOR[card.utilization_level]}`"
        >
          {{ percentText(card.utilization_pct) }}
        </span>
      </div>
      <q-linear-progress
        size="6px"
        :value="barValue(card.utilization_pct)"
        :color="LEVEL_COLOR[card.utilization_level]"
        :aria-label="`${card.account_name}: ${percentText(card.utilization_pct)}`"
      />
    </div>
  </section-card>
</template>

<style scoped>
.credit-empty {
  margin-top: 8px;
}
.credit-card {
  display: flex;
  flex-direction: column;
  width: 100%;
}
.credit-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 4px 0;
}
.credit-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.credit-pct {
  width: 48px;
  text-align: right;
}
</style>
