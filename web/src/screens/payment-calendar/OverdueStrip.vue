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
        <occurrence-menu @link="$emit('link', item)" @skip="$emit('skip', item)" />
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
  display: flex;
  align-items: center;
  gap: 8px;
}
</style>
