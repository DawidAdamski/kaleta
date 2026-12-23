<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * "Post" on an occurrence the bank already paid would write it twice: this lists the
 * ledger rows that could be that payment, and links the one picked.
 */
import { Notify } from 'quasar';
import { ref, shallowRef, watch } from 'vue';
import { api } from '../../api/client';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { plainText, shortDate } from './calendarText';

type Occurrence = components['schemas']['CalendarOccurrence'];
type Candidate = components['schemas']['LinkCandidate'];

const props = defineProps<{ occurrence: Occurrence | null }>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });
const candidates = shallowRef<readonly Candidate[] | null>(null);
const busy = ref(false);

function where(occurrence: Occurrence) {
  return {
    params: { path: { planned_id: occurrence.planned_id, occurrence_date: occurrence.date } },
  };
}

watch(open, async (now) => {
  const occurrence = props.occurrence;
  if (!now || occurrence === null) return;
  candidates.value = null;
  const { data } = await api.GET(
    '/api/v1/payment-calendar/occurrences/{planned_id}/{occurrence_date}/link-candidates',
    where(occurrence),
  );
  if (data !== undefined) candidates.value = data;
  else {
    // Its toast has said why; the occurrence may be gone.
    open.value = false;
    emit('changed');
  }
});

async function link(candidate: Candidate): Promise<void> {
  const occurrence = props.occurrence;
  if (busy.value || occurrence === null) return;
  busy.value = true;
  const { response } = await api.POST(
    '/api/v1/payment-calendar/occurrences/{planned_id}/{occurrence_date}/link',
    { ...where(occurrence), body: { transaction_id: candidate.id } },
  );
  busy.value = false;
  // Another refusal (that row settles something else) leaves the choice open.
  if (!response.ok && response.status !== 404) return;
  if (response.ok) {
    Notify.create({
      type: 'positive',
      message: t('payment_calendar.linked', { name: occurrence.name }),
    });
  }
  open.value = false;
  emit('changed');
}
</script>

<template>
  <q-dialog v-model="open" :aria-label="t('payment_calendar.link_existing')">
    <q-card v-if="occurrence !== null" class="link-card">
      <h2 class="spa-text-heading">
        {{ t('payment_calendar.link_title', { name: occurrence.name }) }}
      </h2>
      <div class="k-muted spa-text-body">
        {{
          t('payment_calendar.link_hint', {
            account: occurrence.account_name,
            date: shortDate(occurrence.date),
          })
        }}
      </div>
      <div v-if="candidates !== null" class="link-list">
        <div v-if="candidates.length === 0" class="k-muted spa-text-body">
          {{ t('payment_calendar.link_none') }}
        </div>
        <div
          v-for="candidate in candidates"
          :key="candidate.id"
          class="k-day-item"
          :data-link-candidate="candidate.id"
        >
          <span class="k-ink spa-text-cell link-text">
            {{ shortDate(candidate.date) }} · {{ candidate.description }}
          </span>
          <span class="k-mono spa-text-cell">{{ plainText(candidate.amount) }}</span>
          <q-btn
            flat
            dense
            no-caps
            class="k-btn-ink"
            :disable="busy"
            :label="t('payment_calendar.link')"
            @click="link(candidate)"
          />
        </div>
      </div>
      <div class="spa-dialog-actions">
        <q-btn v-close-popup flat color="primary" :label="t('common.cancel')" />
      </div>
    </q-card>
  </q-dialog>
</template>

<style scoped>
.link-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  width: 520px;
  max-width: 100%;
  padding: 16px;
}
.link-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.link-text {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
