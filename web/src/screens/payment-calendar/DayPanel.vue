<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The picked day beside the month, not a drawer over it: its In, Out and Net, what is
 * planned on it, its subscription charges and its skipped occurrences, with a button
 * that plans something new for it.
 */
import { computed } from 'vue';
import IconButton from '../../components/IconButton.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { signedFiguresText } from '../../money';
import { chargeLine, dayTitle, inText, plainText, shortDate } from './calendarText';
import OccurrenceItem from './OccurrenceItem.vue';

type Occurrence = components['schemas']['CalendarOccurrence'];
type Skip = components['schemas']['CalendarSkip'];

const props = defineProps<{ day: components['schemas']['CalendarDayResponse'] }>();
defineEmits<{
  close: [];
  add: [];
  post: [occurrence: Occurrence];
  postDay: [occurrences: Occurrence[]];
  link: [occurrence: Occurrence];
  skip: [occurrence: Occurrence];
  unskip: [skip: Skip];
}>();

/** What "Post this day" posts: the day's occurrences that are due, as the API flags them. */
const due = computed(() => props.day.occurrences.filter((occurrence) => occurrence.can_post));
</script>

<template>
  <section class="k-surface k-card-wide k-day-panel day-panel">
    <div class="day-panel-head">
      <h3 class="k-card-title day-panel-title">{{ dayTitle(day) }}</h3>
      <icon-button
        icon="close"
        size="11.08px"
        class="k-muted day-panel-close"
        :name="t('payment_calendar.day_sheet_close')"
        :tooltip="false"
        @click="$emit('close')"
      />
    </div>
    <div class="k-hairline-bottom day-panel-totals k-day-panel-totals">
      <span class="day-panel-total">
        <span class="k-muted spa-text-small">{{ t('payment_calendar.in') }}</span>
        <span class="k-amount k-amount--in spa-text-small">
          {{ inText(day.incoming) }}
        </span>
      </span>
      <span class="day-panel-total">
        <span class="k-muted spa-text-small">{{ t('payment_calendar.out') }}</span>
        <span class="k-amount k-amount--out spa-text-small">
          {{ signedFiguresText(day.outgoing) }}
        </span>
      </span>
      <span class="day-panel-total">
        <span class="k-muted spa-text-small">{{ t('payment_calendar.net') }}</span>
        <span class="k-amount k-ink spa-text-small">{{ plainText(day.net) }}</span>
      </span>
    </div>

    <template v-if="day.occurrences.length || !day.charges.length">
      <div class="k-rail-eyebrow day-panel-eyebrow">{{ t('payment_calendar.day_planned') }}</div>
      <div v-if="day.occurrences.length" class="day-panel-list">
        <occurrence-item
          v-for="occurrence in day.occurrences"
          :key="occurrence.planned_id"
          :occurrence="occurrence"
          @post="$emit('post', occurrence)"
          @link="$emit('link', occurrence)"
          @skip="$emit('skip', occurrence)"
        />
      </div>
      <div v-else class="k-muted spa-text-body">{{ t('payment_calendar.day_empty') }}</div>
    </template>

    <template v-if="day.charges.length">
      <div class="k-rail-eyebrow day-panel-eyebrow day-panel-eyebrow--apart">
        {{ t('payment_calendar.subscription_charges') }}
      </div>
      <div class="day-panel-list">
        <div v-for="charge in day.charges" :key="charge.subscription_id" class="k-day-item">
          <q-icon name="subscriptions" size="17px" class="k-accent-text" />
          <div class="day-panel-name">
            <div class="k-day-item-name day-panel-line">{{ charge.name }}</div>
            <div class="k-day-item-sub day-panel-line">
              {{ chargeLine(charge) }}
            </div>
          </div>
          <span class="k-amount k-amount--out spa-text-cell k-cal-strong">
            {{ signedFiguresText(charge.amount) }}
          </span>
        </div>
      </div>
    </template>

    <template v-if="day.skipped.length">
      <div class="k-rail-eyebrow day-panel-eyebrow day-panel-eyebrow--apart">
        {{ t('payment_calendar.skipped') }}
      </div>
      <div class="day-panel-list">
        <div
          v-for="skip in day.skipped"
          :key="skip.planned_id"
          class="k-day-item day-panel-skipped"
        >
          <span class="k-ink spa-text-cell spa-strong day-panel-name">{{ skip.name }}</span>
          <q-btn
            flat
            dense
            no-caps
            class="k-btn-ink"
            :label="t('payment_calendar.undo_skip')"
            @click="$emit('unskip', skip)"
          />
        </div>
      </div>
    </template>

    <div class="k-day-panel-foot">
      <q-btn
        flat
        dense
        no-caps
        class="k-btn-ink"
        :label="t('payment_calendar.add_for_day_short', { date: shortDate(day.date) })"
        @click="$emit('add')"
      />
      <q-btn
        flat
        dense
        no-caps
        class="k-btn-sunken"
        :disable="due.length === 0"
        :label="t('payment_calendar.post_day')"
        @click="$emit('postDay', due)"
      />
    </div>
  </section>
</template>

<style scoped>
.day-panel {
  display: flex;
  flex-direction: column;
  border-radius: 12px;
}
.day-panel-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
}
.day-panel-title {
  margin: 0;
}
.day-panel-totals {
  display: flex;
  flex-wrap: wrap;
  gap: 18px;
  margin-top: 10px;
  padding-bottom: 16px;
}
.day-panel-total {
  display: flex;
  align-items: baseline;
  /* One text space between a label and its figure, as `3c` writes "In +0,00". */
  gap: 3px;
}
.day-panel-eyebrow {
  margin: 16px 0 10px;
}
.day-panel-eyebrow--apart {
  margin-top: 20px;
}
.day-panel-list {
  display: flex;
  flex-direction: column;
  gap: 9px;
}
.day-panel-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.day-panel-line {
  overflow: hidden;
  text-overflow: ellipsis;
}
/* `3c` draws a bare 19px glyph on the title's baseline. The button is sized so its glyph
   is 19px (1.715em) and pulls its round box in by the rest, so the head row is as tall
   as the title rather than as the button. */
.day-panel-close {
  margin: -3.8px;
}
.day-panel-skipped {
  opacity: 0.7;
}
@media (max-width: 767.98px) {
  .day-panel {
    width: 100%;
  }
}
</style>
