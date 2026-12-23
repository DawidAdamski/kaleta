<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** The card over the table with the plans whose latest payment came in at another price. */
import { Notify } from 'quasar';
import { ref } from 'vue';
import { api } from '../../api/client';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { figuresText } from '../../money';
import { changeText } from './plannedText';

type Drift = components['schemas']['PlannedPriceDrift'];

defineProps<{ drifts: readonly Drift[] }>();
const emit = defineEmits<{ changed: [] }>();
/** The plan being updated: a second click on its button waits for the first. */
const busy = ref<number | null>(null);

function rowText(drift: Drift): string {
  return t('planned.drift_row', {
    planned: figuresText(drift.planned_amount),
    paid: figuresText(drift.payment_amount),
    date: drift.payment_date,
    change: changeText(drift.change_pct),
  });
}

async function accept(drift: Drift): Promise<void> {
  if (busy.value !== null) return;
  busy.value = drift.planned_id;
  const { response } = await api.POST('/api/v1/planned-transactions/{pt_id}/accept-price', {
    params: { path: { pt_id: drift.planned_id } },
    body: { amount: drift.payment_amount },
  });
  busy.value = null;
  if (response.ok) {
    const amount = figuresText(drift.payment_amount);
    Notify.create({
      type: 'positive',
      message: t('planned.drift_updated', { name: drift.name, amount }),
    });
  }
  // Also after a refusal: the plan may be gone already.
  emit('changed');
}
</script>

<template>
  <section class="k-surface planned-drifts" aria-labelledby="planned-drifts-heading">
    <h3 id="planned-drifts-heading" class="spa-text-heading k-heading">
      {{ t('planned.drift_heading') }}
    </h3>
    <div class="spa-text-body k-muted">{{ t('planned.drift_hint') }}</div>
    <div v-for="drift in drifts" :key="drift.planned_id" class="planned-drift">
      <q-icon
        :name="drift.change_pct.startsWith('-') ? 'trending_down' : 'trending_up'"
        color="warning"
      />
      <div class="spa-grow">
        <div class="spa-text-body spa-strong">{{ drift.name }}</div>
        <div class="spa-text-small k-muted">{{ rowText(drift) }}</div>
      </div>
      <q-btn
        unelevated
        size="sm"
        color="primary"
        icon="check"
        :loading="busy === drift.planned_id"
        :label="t('planned.drift_accept', { amount: figuresText(drift.payment_amount) })"
        @click="accept(drift)"
      />
    </div>
  </section>
</template>

<style scoped>
.planned-drifts {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 20px;
  border-radius: 12px;
}
.planned-drift {
  display: flex;
  align-items: center;
  gap: 12px;
}
</style>
