<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * A planned occurrence in the day panel: what, from where, how much, and what can be
 * done with it. Only one that is due (`can_post`) carries the actions.
 */
import IconButton from '../../components/IconButton.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { occurrenceLine, occurrenceText, toneClass } from './calendarText';
import OccurrenceMenu from './OccurrenceMenu.vue';

defineProps<{ occurrence: components['schemas']['CalendarOccurrence'] }>();
defineEmits<{ post: []; link: []; skip: [] }>();
</script>

<template>
  <div class="k-day-item">
    <div class="day-item-text">
      <div class="k-ink spa-text-cell spa-strong day-item-name">{{ occurrence.name }}</div>
      <div class="k-muted spa-text-small day-item-name day-item-sub">
        {{ occurrenceLine(occurrence) }}
      </div>
    </div>
    <span class="k-amount spa-text-cell spa-strong" :class="toneClass(occurrence.direction)">
      {{ occurrenceText(occurrence) }}
    </span>
    <template v-if="occurrence.can_post">
      <icon-button
        icon="publish"
        size="sm"
        color="primary"
        :name="t('payment_calendar.post')"
        @click="$emit('post')"
      />
      <occurrence-menu @link="$emit('link')" @skip="$emit('skip')" />
    </template>
  </div>
</template>

<style scoped>
.day-item-text {
  flex: 1;
  min-width: 0;
}
.day-item-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.day-item-sub {
  margin-top: 2px;
}
.k-day-item > .k-amount {
  white-space: nowrap;
}
</style>
