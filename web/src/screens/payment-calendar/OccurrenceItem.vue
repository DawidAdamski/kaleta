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
      <div class="k-day-item-name day-item-line">{{ occurrence.name }}</div>
      <div class="k-day-item-sub day-item-line">
        {{ occurrenceLine(occurrence) }}
      </div>
    </div>
    <span class="k-amount spa-text-cell k-cal-strong" :class="toneClass(occurrence.direction)">
      {{ occurrenceText(occurrence) }}
    </span>
    <span v-if="occurrence.can_post" class="day-item-actions">
      <icon-button
        icon="publish"
        size="sm"
        color="primary"
        :name="t('payment_calendar.post')"
        @click="$emit('post')"
      />
      <occurrence-menu @link="$emit('link')" @skip="$emit('skip')" />
    </span>
  </div>
</template>

<style scoped>
.day-item-text {
  flex: 1;
  min-width: 0;
}
.day-item-line {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.k-day-item {
  position: relative;
}
.k-day-item > .k-amount {
  white-space: nowrap;
}
/* `3c` draws a row as its text and its amount. Posting, linking and skipping lie over
   the row's right end and show while the pointer is on the row or the keyboard is in
   it (the buttons stay in the tab order), so they cost the sub line no width. */
.day-item-actions {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  display: flex;
  align-items: center;
  gap: 2px;
  padding: 0 10px 0 24px;
  border-radius: 0 9px 9px 0;
  background: linear-gradient(to right, transparent, var(--k-surface) 20px);
  opacity: 0;
  transition: opacity 0.12s ease;
}
.k-day-item:hover > .day-item-actions,
.k-day-item:focus-within > .day-item-actions {
  opacity: 1;
}
/* No pointer to hover with: the buttons sit in the row, as they always did. */
@media (hover: none) {
  .day-item-actions {
    position: static;
    padding: 0;
    background: none;
    opacity: 1;
  }
}
</style>
