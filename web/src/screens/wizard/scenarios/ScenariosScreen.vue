<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * What-if: changes laid over an account's forecast, with what they do to it. The
 * list of changes lives in this component and nowhere else (KAL-WIF-006): leaving
 * the page forgets it. Every figure comes from `POST /forecast/simulation`; only the
 * answer to the latest question is shown.
 */
import { computed, ref, shallowRef } from 'vue';
import { api } from '../../../api/client';
import { useList } from '../../../api/list';
import EChart from '../../../components/EChart.vue';
import type { ChartColours } from '../../../components/charts';
import PageTitle from '../../../components/PageTitle.vue';
import type { components } from '../../../generated/api';
import { t, tPlural } from '../../../i18n';
import AppLink from '../../../shell/AppLink.vue';
import { forecastChartOption } from '../../forecast/forecastChart';
import { netTone } from '../../transactions/ledgerText';
import DeltaForm from './DeltaForm.vue';
import {
  HORIZONS,
  KINDS,
  deltaSummary,
  figureOrDash,
  monthsOrDash,
  type Delta,
  type DeltaKind,
} from './scenarioText';

type Answer = components['schemas']['ScenarioSimulationResponse'];

/** The select's stand-in for "all accounts": Quasar reads `null` as no choice. */
const ALL = 0;

const accountList = useList(() => api.GET('/api/v1/accounts/'));
const alphabet = new Intl.Collator('pl');
const accountOptions = computed(() => [
  { value: ALL, label: t('forecast.all_accounts') },
  ...[...(accountList.items.value ?? [])]
    .sort((a, b) => alphabet.compare(a.name, b.name))
    .map((account) => ({ value: account.id, label: account.name })),
]);
const horizonOptions = HORIZONS.map((months) => ({
  value: months,
  label: tPlural('scenarios.horizon', months, { months }),
}));

const account = ref(ALL);
const horizon = ref<number>(12);
const deltas = shallowRef<readonly Delta[]>([]);
const answer = shallowRef<Answer | null>(null);

let latest = 0;

/**
 * Run the simulation of `list` on the controls as they are. True when the API took
 * it; a refusal has been shown by then, at its field or as a toast. An answer that
 * a later question overtook is dropped, and the list stays as that question has it.
 */
async function simulate(list: readonly Delta[]): Promise<boolean> {
  latest += 1;
  const mine = latest;
  const { data } = await api.POST('/api/v1/forecast/simulation', {
    body: {
      account_id: account.value === ALL ? null : account.value,
      horizon_months: horizon.value,
      deltas: [...list],
    },
  });
  if (mine !== latest) return false;
  if (data === undefined) return false;
  answer.value = data;
  deltas.value = list;
  return true;
}

function rerun(): void {
  void simulate(deltas.value);
}

void simulate([]);

const formKind = ref<DeltaKind>('one_off');
const formOpen = ref(false);

function openForm(kind: DeltaKind): void {
  formKind.value = kind;
  formOpen.value = true;
}

function add(delta: Delta): Promise<boolean> {
  return simulate([...deltas.value, delta]);
}

function remove(index: number): void {
  void simulate(deltas.value.filter((_, at) => at !== index));
}

function clearAll(): void {
  void simulate([]);
}

const verdict = computed(() => answer.value?.verdict ?? null);
const accountName = computed(() => {
  const shown = answer.value;
  if (shown === null) return '';
  return shown.account_id === null ? t('forecast.all_accounts') : shown.account_name;
});
const build = computed(() => {
  const shown = answer.value;
  return (colours: ChartColours) => (shown === null ? {} : forecastChartOption(shown, colours));
});
</script>

<template>
  <div class="scenarios-screen">
    <page-title :title="t('scenarios.title')" :subtitle="t('scenarios.subtitle')" />

    <q-card class="k-surface scenarios-card">
      <div class="scenarios-controls">
        <q-select
          v-model="account"
          class="scenarios-account"
          :options="accountOptions"
          emit-value
          map-options
          :label="t('forecast.account')"
          @update:model-value="rerun"
        />
        <q-select
          v-model="horizon"
          class="scenarios-horizon"
          :options="horizonOptions"
          emit-value
          map-options
          :label="t('scenarios.horizon_months')"
          @update:model-value="rerun"
        />
      </div>
      <div class="scenarios-kinds">
        <q-btn
          v-for="kind in KINDS"
          :key="kind"
          flat
          dense
          color="primary"
          icon="add"
          :label="t(`scenarios.add_${kind}`)"
          @click="openForm(kind)"
        />
      </div>
    </q-card>

    <q-card class="k-surface scenarios-card">
      <div class="scenarios-head">
        <h3 class="spa-text-heading k-heading">{{ t('scenarios.deltas_heading') }}</h3>
        <q-btn
          v-if="deltas.length > 0"
          flat
          dense
          color="primary"
          :label="t('scenarios.clear_all')"
          @click="clearAll"
        />
      </div>
      <div v-if="deltas.length === 0" class="spa-text-body k-muted">
        {{ t('scenarios.no_deltas') }}
      </div>
      <div
        v-for="(delta, index) in deltas"
        :key="`${index}-${delta.label}`"
        class="scenarios-delta k-hairline-bottom"
      >
        <div class="scenarios-delta-text">
          <div class="spa-text-body spa-strong k-ink scenarios-delta-label">{{ delta.label }}</div>
          <div class="spa-text-small k-muted">{{ deltaSummary(delta) }}</div>
        </div>
        <q-btn
          flat
          dense
          round
          icon="close"
          :aria-label="t('common.remove')"
          @click="remove(index)"
        />
      </div>
    </q-card>

    <div v-if="answer === null" class="spa-text-body k-muted">{{ t('scenarios.running') }}</div>
    <q-card
      v-else-if="answer.insufficient_data || verdict === null"
      class="k-surface scenarios-card"
    >
      <div class="spa-text-body k-muted">{{ t('forecast.insufficient') }}</div>
    </q-card>
    <template v-else>
      <q-card class="k-surface scenarios-card">
        <h3 class="spa-text-heading k-heading">{{ t('scenarios.verdict_heading') }}</h3>
        <div class="scenarios-figures">
          <div data-verdict="monthly_delta">
            <div class="spa-text-body k-muted">{{ t('scenarios.monthly_delta') }}</div>
            <div class="spa-text-title k-mono" :class="netTone(verdict.monthly_delta)">
              {{ figureOrDash(verdict.monthly_delta) }}
            </div>
          </div>
          <div data-verdict="balance">
            <div class="spa-text-body k-muted">{{ t('scenarios.balance_at_horizon') }}</div>
            <div class="spa-text-subheading k-mono k-ink">
              {{
                t('scenarios.before_after', {
                  before: figureOrDash(verdict.balance_before),
                  after: figureOrDash(verdict.balance_after),
                })
              }}
            </div>
          </div>
          <div data-verdict="runway">
            <div class="scenarios-runway-title">
              <span class="spa-text-body k-muted">{{ t('scenarios.runway') }}</span>
              <app-link path="/wizard/safety-funds" class="spa-text-small">{{
                t('scenarios.runway_link')
              }}</app-link>
            </div>
            <div class="spa-text-subheading k-mono k-ink">
              {{
                t('scenarios.before_after', {
                  before: monthsOrDash(verdict.runway_before),
                  after: monthsOrDash(verdict.runway_after),
                })
              }}
            </div>
          </div>
        </div>
        <div
          v-if="verdict.outcome === 'goes_negative'"
          class="spa-text-body k-amount--out"
          role="status"
        >
          {{ t('scenarios.goes_negative', { date: verdict.first_negative_after ?? '' }) }}
        </div>
        <div v-else-if="verdict.outcome === 'still_negative'" class="spa-text-body k-muted">
          {{
            t('scenarios.still_negative', {
              before: verdict.first_negative_before ?? '—',
              after: verdict.first_negative_after ?? '—',
            })
          }}
        </div>
        <div v-else class="spa-text-body k-amount--in">{{ t('scenarios.stays_positive') }}</div>
      </q-card>

      <q-card class="k-surface scenarios-card">
        <h3 class="spa-text-heading k-heading">
          {{ t('scenarios.chart_heading', { account: accountName }) }}
        </h3>
        <div class="scenarios-chart">
          <e-chart :build="build" :name="t('scenarios.chart_heading', { account: accountName })" />
        </div>
        <app-link path="/forecast" class="spa-text-small">{{
          t('scenarios.forecast_link')
        }}</app-link>
      </q-card>
    </template>

    <delta-form v-model="formOpen" :kind="formKind" :index="deltas.length" :add="add" />
  </div>
</template>

<style scoped>
.scenarios-screen {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.scenarios-card {
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.scenarios-card h3 {
  margin: 0;
}
.scenarios-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 16px;
}
.scenarios-account {
  width: 14rem;
}
.scenarios-horizon {
  width: 10rem;
}
.scenarios-kinds {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.scenarios-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.scenarios-delta {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px 0;
}
.scenarios-delta-text {
  flex: 1;
  min-width: 0;
}
.scenarios-delta-label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.scenarios-figures {
  display: flex;
  flex-wrap: wrap;
  gap: 32px;
}
.scenarios-runway-title {
  display: flex;
  align-items: center;
  gap: 8px;
}
.scenarios-chart {
  height: 384px;
}
</style>

<style>
/* The wide page of the old one (`page_layout(wide=True)`). */
.spa-page:has(.scenarios-screen) {
  max-width: 96rem;
}
</style>
