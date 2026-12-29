<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The total balance in 30 days, as a figure. Its own request, because the forecast
 * can take seconds on the first visit of the day: only this figure waits for it. A
 * dash when the forecast has no answer, or could not be asked.
 */
import { computed } from 'vue';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';

defineProps<{ figureClass: string }>();

const { value: prediction, failed } = useAnswer(() => api.GET('/api/v1/dashboard/prediction'));
const text = computed(() => {
  if (prediction.value === null) return failed.value ? '—' : null;
  const balance = prediction.value.balance_30d;
  return balance === null ? '—' : figuresText(balance);
});
</script>

<template>
  <div v-if="text !== null" :class="figureClass">{{ text }}</div>
  <q-skeleton
    v-else
    type="text"
    class="k-skeleton prediction-wait"
    role="status"
    :aria-label="t('dashboard.widget_loading')"
  />
</template>

<style scoped>
.prediction-wait {
  width: 96px;
}
</style>
