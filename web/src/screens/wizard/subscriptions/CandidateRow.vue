<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** A recurring charge the detector found: track it, plan it, or say it is none. */
import IconButton from '../../../components/IconButton.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';
import { cadenceText, dayText } from './subscriptionText';

defineProps<{ candidate: components['schemas']['SubscriptionCandidateResponse'] }>();
defineEmits<{ track: []; plan: []; dismiss: [] }>();
</script>

<template>
  <div class="subs-candidate">
    <q-icon name="autorenew" size="1.3rem" color="primary" />
    <div class="subs-main">
      <div class="spa-text-body spa-strong subs-name">{{ candidate.name }}</div>
      <div class="spa-text-small k-muted">
        {{
          t('subscriptions.detector_occurrences', {
            count: candidate.occurrences,
            date: dayText(candidate.last_seen_at),
          })
        }}
      </div>
    </div>
    <span class="spa-text-small k-muted subs-cadence">
      {{ cadenceText(candidate.cadence_kind, candidate.cadence_days) }}
    </span>
    <span class="k-amount k-amount--out k-mono spa-text-body subs-amount">
      {{ figuresText(candidate.amount) }}
    </span>
    <q-btn
      unelevated
      color="primary"
      size="sm"
      icon="check"
      :label="t('subscriptions.detector_confirm')"
      @click="$emit('track')"
    />
    <q-btn
      v-if="candidate.can_plan"
      outline
      color="primary"
      size="sm"
      icon="event_repeat"
      :label="t('subscriptions.detector_plan')"
      @click="$emit('plan')"
    />
    <icon-button
      icon="close"
      color="grey-7"
      :name="t('subscriptions.detector_dismiss')"
      @click="$emit('dismiss')"
    />
  </div>
</template>

<style scoped>
.subs-candidate {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  padding: 8px 0;
}
.subs-main {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 160px;
}
.subs-name {
  overflow-wrap: anywhere;
}
.subs-cadence {
  width: 80px;
  text-align: right;
}
.subs-amount {
  width: 96px;
  text-align: right;
}
</style>
