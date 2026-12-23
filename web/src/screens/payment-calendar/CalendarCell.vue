<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * One day of the month: its number, the net figure and one dot per thing happening.
 * A button with no name of its own: a screen reader reads the day, its figure and its
 * marks inside it (KAL-UIX-008). `data-day` names the day for tests and the fidelity shoot.
 */
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { cellText, dayNumber, toneClass } from './calendarText';

defineProps<{ day: components['schemas']['CalendarDayResponse']; selected: boolean }>();
defineEmits<{ open: [] }>();

/**
 * The API's `dots` say which way each item moves money, and the colour follows them.
 * `flat` is a transfer between the member's own accounts, and also a projected
 * subscription charge: a charge cannot be posted, so it is drawn flat, apart from the
 * planned items that can (`DayMarks` in payment_calendar_service.py). Its money still
 * counts in the day's net, so a day with only a charge reads red with a beige dot.
 */
const DOTS = { in: 'k-cal-dot--in', out: 'k-cal-dot--out', flat: 'k-cal-dot--flat' } as const;
</script>

<template>
  <button
    type="button"
    class="k-plain-button k-cal-day cal-cell"
    :class="{ 'k-cal-day--today': day.is_today, 'k-cal-day--selected': selected }"
    :data-day="day.date"
    @click="$emit('open')"
  >
    <span class="cal-cell-head">
      <span
        class="k-mono spa-text-body"
        :class="
          day.is_today || selected
            ? 'k-ink k-cal-strong'
            : day.is_weekend
              ? 'k-muted spa-strong'
              : 'k-cal-num spa-strong'
        "
      >
        {{ dayNumber(day.date) }}
      </span>
      <span v-if="day.is_today" class="k-cal-today">{{ t('payment_calendar.today_marker') }}</span>
    </span>
    <span
      v-if="day.net_direction !== null"
      class="k-amount k-mono spa-text-small spa-strong cal-cell-net"
      :class="toneClass(day.net_direction)"
    >
      {{ cellText(day.net) }}
    </span>
    <span v-if="day.dots.length" class="cal-cell-dots">
      <span v-for="(dot, index) in day.dots" :key="index" class="k-cal-dot" :class="DOTS[dot]" />
      <span v-if="day.more" class="k-muted k-mono spa-text-small">
        {{ t('payment_calendar.more_items', { count: day.more }) }}
      </span>
    </span>
  </button>
</template>

<style scoped>
.cal-cell {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  /* 84px of content in `3c`, with its padding and border. */
  min-height: 102px;
  min-width: 0;
}
/* A narrow column (the drawer open at 1280px) puts TODAY under the number rather than
   past the cell's edge. */
.cal-cell-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 4px;
  width: 100%;
}
.cal-cell-net {
  margin-top: 6px;
}
.cal-cell-dots {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 3px;
  margin-top: 6px;
}
@media (max-width: 767.98px) {
  .cal-cell {
    min-height: 56px;
    padding: 5px;
  }
  /* Seven columns on a phone leave no room for a figure; the panel below says it. */
  .cal-cell-net,
  .k-cal-today {
    display: none;
  }
}
</style>
