<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** A plan that carries charges dated before it. */
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';
import { cadenceText, datesText } from './radarText';

defineProps<{ row: components['schemas']['RadarPlannedRow'] }>();
</script>

<template>
  <div class="radar-row k-hairline-bottom" role="listitem">
    <q-icon name="event_repeat" size="1.3rem" class="k-accent-text" />
    <div class="radar-main">
      <div class="spa-text-body spa-strong radar-name">{{ row.name }}</div>
      <div class="spa-text-small k-muted">
        {{ t('unplanned_radar.planned_linked', { count: row.linked_count }) }}
      </div>
      <div class="spa-text-small k-muted">{{ datesText(row.linked_dates) }}</div>
    </div>
    <span class="spa-text-small k-muted radar-side">
      {{ cadenceText(row.frequency, row.interval) }}
    </span>
    <span class="spa-text-small k-muted radar-side">
      {{ t('unplanned_radar.planned_starts', { date: row.start_date }) }}
    </span>
    <span class="k-amount k-amount--out k-mono spa-text-body radar-figure">
      {{ figuresText(row.amount) }}
    </span>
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
  width: 160px;
  text-align: right;
}
.radar-figure {
  width: 96px;
  text-align: right;
}
</style>
