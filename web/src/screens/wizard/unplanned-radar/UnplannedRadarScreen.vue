<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The unplanned expenses radar. One read gives the candidates, their totals and the
 * plans that carry earlier charges; planning and dismissing name a candidate by its
 * key, and the server finds it again.
 */
import { Notify } from 'quasar';
import { ref, shallowRef } from 'vue';
import { api } from '../../../api/client';
import { useAnswer, useList } from '../../../api/list';
import LoadFailed from '../../../components/LoadFailed.vue';
import PageTitle from '../../../components/PageTitle.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';
import AppLink from '../../../shell/AppLink.vue';
import CandidateRow from './CandidateRow.vue';
import PlanForm from './PlanForm.vue';
import PlannedRow from './PlannedRow.vue';

type Candidate = components['schemas']['RadarCandidateResponse'];

const { value: radar, failed, reload } = useAnswer(() => api.GET('/api/v1/unplanned-radar/'));
const accounts = useList(() => api.GET('/api/v1/accounts/'));
const categories = useList(() => api.GET('/api/v1/categories/options'));

const planOpen = ref(false);
const candidate = shallowRef<Candidate | null>(null);
/** A dismissal under way: a second click waits for the first answer. */
const busy = ref(false);

function plan(found: Candidate): void {
  candidate.value = found;
  planOpen.value = true;
}

async function dismiss(found: Candidate): Promise<void> {
  if (busy.value) return;
  busy.value = true;
  try {
    const { response } = await api.POST('/api/v1/unplanned-radar/candidates/dismiss', {
      body: { key: found.key },
    });
    if (response.ok) Notify.create({ type: 'info', message: t('unplanned_radar.dismissed_msg') });
    await reload();
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <page-title :title="t('unplanned_radar.title')" :subtitle="t('unplanned_radar.subtitle')" />
  <load-failed v-if="radar === null && failed" @retry="reload" />
  <template v-else-if="radar">
    <q-card flat class="k-surface radar-card">
      <div class="radar-head">
        <div class="spa-grow">
          <div class="radar-title">
            <q-icon name="build_circle" size="1.4rem" class="k-accent-text" />
            <h3 class="spa-text-heading k-heading">{{ t('unplanned_radar.summary_heading') }}</h3>
          </div>
          <div class="spa-text-body k-muted">
            {{
              radar.summary.candidate_count
                ? t('unplanned_radar.summary_body', {
                    count: radar.summary.candidate_count,
                    yearly: figuresText(radar.summary.yearly_total),
                    monthly: figuresText(radar.summary.monthly_equivalent),
                  })
                : t('unplanned_radar.summary_empty')
            }}
          </div>
        </div>
        <app-link path="/wizard/safety-funds" class="radar-link">
          <q-btn
            flat
            color="primary"
            size="sm"
            icon="savings"
            :label="t('unplanned_radar.summary_cta')"
          />
        </app-link>
      </div>
    </q-card>

    <q-card flat class="k-surface radar-card">
      <div>
        <h3 class="spa-text-heading k-heading">{{ t('unplanned_radar.candidates_heading') }}</h3>
        <div class="spa-text-body k-muted">{{ t('unplanned_radar.candidates_hint') }}</div>
      </div>
      <div v-if="radar.candidates.length === 0" class="spa-text-body k-muted">
        {{ t('unplanned_radar.candidates_empty') }}
      </div>
      <div v-else role="list" :aria-label="t('unplanned_radar.candidates_heading')">
        <candidate-row
          v-for="found in radar.candidates"
          :key="found.key"
          :candidate="found"
          @plan="plan(found)"
          @dismiss="dismiss(found)"
        />
      </div>
    </q-card>

    <q-card flat class="k-surface radar-card">
      <div class="radar-head">
        <div class="spa-grow">
          <h3 class="spa-text-heading k-heading">{{ t('unplanned_radar.planned_heading') }}</h3>
          <div class="spa-text-body k-muted">{{ t('unplanned_radar.planned_hint') }}</div>
        </div>
        <app-link path="/payment-calendar" class="radar-link">
          <q-btn
            flat
            color="primary"
            size="sm"
            icon="calendar_month"
            :label="t('unplanned_radar.view_calendar')"
          />
        </app-link>
      </div>
      <div v-if="radar.planned.length === 0" class="spa-text-body k-muted">
        {{ t('unplanned_radar.planned_empty') }}
      </div>
      <div v-else role="list" :aria-label="t('unplanned_radar.planned_heading')">
        <planned-row v-for="row in radar.planned" :key="row.planned_id" :row="row" />
      </div>
    </q-card>
  </template>

  <plan-form
    v-model="planOpen"
    :candidate="candidate"
    :accounts="accounts.items.value ?? []"
    :categories="categories.items.value ?? []"
    @changed="reload"
  />
</template>

<style scoped>
.radar-card {
  display: flex;
  flex-direction: column;
  gap: 16px;
  margin-top: 16px;
  padding: 20px;
  border-radius: 12px;
}
.radar-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}
.radar-title {
  display: flex;
  align-items: center;
  gap: 8px;
}
.radar-link {
  display: inline-flex;
  text-decoration: none;
}
h3 {
  margin: 0;
}
</style>
