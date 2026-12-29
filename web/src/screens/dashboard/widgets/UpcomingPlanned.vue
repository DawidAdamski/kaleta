<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Upcoming planned: what plans bring in the next 14 days. An occurrence that is due
 * (`can_post`) is posted from here, through the payment calendar's own call, which
 * refuses one that is not. Income reads plus, an expense minus, and a transfer between
 * one's own accounts has no sign.
 */
import { Notify } from 'quasar';
import { computed, ref } from 'vue';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { moneyText, signedListText } from '../../../money';
import { useSessionStore } from '../../../stores/session';
import ActivityCard from './ActivityCard.vue';

type Occurrence = components['schemas']['CalendarOccurrence'];
type Direction = Occurrence['direction'];

defineProps<{ cols: number; rows: number }>();

const TONE: Readonly<Record<Direction, string>> = {
  in: 'k-amount--in',
  out: 'k-amount--out',
  flat: 'k-amount--neutral',
};

const { currency } = useSessionStore().current();
const answer = useAnswer(() => api.GET('/api/v1/dashboard/upcoming-planned'));
const upcoming = answer.value;
const failed = computed(() => answer.failed.value && upcoming.value === null);
/** One post at a time: a second click while the first is on its way does nothing. */
const posting = ref(false);

function amountText(occurrence: Occurrence): string {
  return occurrence.direction === 'flat'
    ? moneyText(occurrence.amount, currency)
    : `${signedListText(occurrence.amount)} ${currency}`;
}

async function post(occurrence: Occurrence): Promise<void> {
  if (posting.value) return;
  posting.value = true;
  try {
    const { data } = await api.POST('/api/v1/payment-calendar/post', {
      body: { occurrences: [{ planned_id: occurrence.planned_id, date: occurrence.date }] },
    });
    if (data) {
      Notify.create({
        type: 'positive',
        message: t('dashboard_widgets.posted_planned', { name: occurrence.name }),
      });
    }
    // Posted, or refused because the plan or the date is gone: the list is read again.
    await answer.reload();
  } finally {
    posting.value = false;
  }
}
</script>

<template>
  <activity-card
    :title="t('dashboard_widgets.upcoming_planned')"
    :subtitle="t('dashboard_widgets.upcoming_planned_sub')"
    :loading="upcoming === null"
    :failed="failed"
    @retry="answer.reload"
  >
    <template v-if="upcoming">
      <div v-if="!upcoming.rows.length" class="k-muted spa-text-body">
        {{ t('dashboard_widgets.nothing_planned') }}
      </div>
      <div v-else class="upcoming-rows">
        <div
          v-for="occurrence in upcoming.rows"
          :key="`${occurrence.planned_id}-${occurrence.date}`"
          class="upcoming-row"
        >
          <div class="upcoming-text">
            <div class="spa-text-body upcoming-line">{{ occurrence.name }}</div>
            <div class="k-muted spa-text-small">{{ occurrence.date }}</div>
          </div>
          <span
            class="k-amount spa-text-body spa-strong upcoming-amount"
            :class="TONE[occurrence.direction]"
          >
            {{ amountText(occurrence) }}
          </span>
          <q-btn
            v-if="occurrence.can_post"
            flat
            dense
            no-caps
            size="sm"
            color="primary"
            icon="publish"
            :label="t('dashboard_widgets.post_planned')"
            :loading="posting"
            @click="post(occurrence)"
          />
        </div>
      </div>
    </template>
  </activity-card>
</template>

<style scoped>
.upcoming-rows {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-top: 4px;
}
.upcoming-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.upcoming-text {
  flex: 1;
  min-width: 0;
}
.upcoming-line {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.upcoming-amount {
  flex: none;
}
</style>
