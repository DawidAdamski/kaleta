<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** An irregular cost the radar found: plan it, or say it does not repeat. */
import IconButton from '../../../components/IconButton.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';
import { cadenceText, datesText } from './radarText';

defineProps<{ candidate: components['schemas']['RadarCandidateResponse'] }>();
defineEmits<{ plan: []; dismiss: [] }>();
</script>

<template>
  <div class="radar-row k-hairline-bottom" role="listitem">
    <q-icon name="search" size="1.3rem" class="k-accent-text" />
    <div class="radar-main">
      <div class="spa-text-body spa-strong radar-name">{{ candidate.name }}</div>
      <div class="spa-text-small k-muted">
        {{
          t('unplanned_radar.occurrences', {
            count: candidate.occurrences,
            date: candidate.last_seen_at,
          })
        }}
      </div>
      <div class="spa-text-small k-muted">{{ datesText(candidate.occurrence_dates) }}</div>
    </div>
    <div class="radar-side radar-when">
      <span class="spa-text-small k-muted">
        {{ cadenceText(candidate.frequency, candidate.interval) }}
      </span>
      <span class="spa-text-small k-muted">
        {{ t('unplanned_radar.next_expected', { date: candidate.next_expected_at }) }}
      </span>
    </div>
    <div class="radar-side radar-amount">
      <span class="k-amount k-amount--out k-mono spa-text-body">
        {{ figuresText(candidate.typical_amount) }}
      </span>
      <span class="spa-text-small k-muted">
        {{
          t('unplanned_radar.yearly_estimate', { amount: figuresText(candidate.yearly_estimate) })
        }}
      </span>
    </div>
    <q-btn
      unelevated
      color="primary"
      size="sm"
      icon="event_repeat"
      :label="t('unplanned_radar.plan_it')"
      @click="$emit('plan')"
    />
    <icon-button
      icon="close"
      color="grey-7"
      :name="t('unplanned_radar.dismiss')"
      @click="$emit('dismiss')"
    />
  </div>
</template>

<style scoped>
.radar-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  padding: 8px 0;
}
.radar-main {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 180px;
}
.radar-name {
  overflow-wrap: anywhere;
}
.radar-side {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  text-align: right;
}
.radar-when {
  width: 160px;
}
.radar-amount {
  width: 128px;
}
</style>
