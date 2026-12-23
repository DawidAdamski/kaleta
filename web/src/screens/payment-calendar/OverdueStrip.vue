<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Everything already late, on one line above the month, visible from any month: what
 * is late, since when, for how much, and one button that posts exactly those items.
 */
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { occurrenceText, shortDate } from './calendarText';
import OccurrenceMenu from './OccurrenceMenu.vue';

type Occurrence = components['schemas']['CalendarOccurrence'];

defineProps<{ items: readonly Occurrence[]; busy: boolean }>();
defineEmits<{ post: []; link: [occurrence: Occurrence]; skip: [occurrence: Occurrence] }>();
</script>

<template>
  <div class="k-overdue-strip">
    <q-icon name="error_outline" size="19px" />
    <template v-for="(item, index) in items" :key="`${item.planned_id}-${item.date}`">
      <span v-if="index" class="k-overdue-rule" />
      <span role="group" :aria-label="item.name" class="overdue-item">
        <span class="k-overdue-text">
          {{ t('payment_calendar.overdue_since', { date: shortDate(item.date), name: item.name }) }}
        </span>
        <span class="k-overdue-amount">{{ occurrenceText(item) }}</span>
        <span class="overdue-item-menu">
          <occurrence-menu @link="$emit('link', item)" @skip="$emit('skip', item)" />
        </span>
      </span>
    </template>
    <span class="spa-grow" />
    <q-btn
      flat
      dense
      no-caps
      class="k-btn-ink"
      :loading="busy"
      :label="t('payment_calendar.post_n', { count: items.length })"
      @click="$emit('post')"
    />
  </div>
</template>

<style scoped>
.overdue-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 16px;
}
/* `3c` draws a late item as its words and its amount. Linking and skipping lie over the
   item's right end and show while the pointer is on it or the keyboard is in it (the
   button stays in the tab order), as on the day sheet's rows. */
.overdue-item-menu {
  position: absolute;
  top: 50%;
  right: -4px;
  display: flex;
  padding-left: 20px;
  background: linear-gradient(to right, transparent, var(--k-surface-notice) 16px);
  transform: translateY(-50%);
  opacity: 0;
  transition: opacity 0.12s ease;
}
.overdue-item:hover > .overdue-item-menu,
.overdue-item:focus-within > .overdue-item-menu {
  opacity: 1;
}
/* No pointer to hover with: the menu sits after the amount, as it always did. */
@media (hover: none) {
  .overdue-item-menu {
    position: static;
    padding: 0;
    background: none;
    transform: none;
    opacity: 1;
  }
}
</style>
