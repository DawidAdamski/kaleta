<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Where the balance is heading (artboard `3a`): four figures, the chart with its
 * what-ifs, the first 14 days and what is planned in the period.
 *
 * The forecast runs when the page opens. A change of account or horizon runs it
 * again after a short pause; with Prophet, which takes seconds, it waits for
 * Re-run instead and says so. A preset or a what-if never waits: the server
 * shifts the forecast it has already made (KAL-FCT-013), so the figures change
 * without the skeleton. Everything the page shows is composed by
 * `POST /forecast/view`.
 */
import { computed, ref, shallowRef, watch } from 'vue';
import { api } from '../../api/client';
import { useAnswer } from '../../api/list';
import { onRefusal } from '../../api/session';
import EChart from '../../components/EChart.vue';
import type { ChartColours } from '../../components/charts';
import LoadFailed from '../../components/LoadFailed.vue';
import type { components } from '../../generated/api';
import { t, type MessageKey } from '../../i18n';
import { signedFiguresText } from '../../money';
import { netTone } from '../transactions/ledgerText';
import { forecastChartOption } from './forecastChart';
import {
  confidenceText,
  dayMonth,
  fullDate,
  plainText,
  signedMoneyText,
  signedPlainText,
} from './forecastText';
import ScenarioForm from './ScenarioForm.vue';

type View = components['schemas']['ForecastViewResponse'];
type Settings = components['schemas']['ForecastSettings-Output'];
type Scenario = components['schemas']['ForecastScenarioInput-Output'];
type Preset = Settings['preset'];
type Horizon = Settings['horizon_days'];

/** Where the Prophet footnote points. */
const PROPHET_DOCS_URL = 'https://github.com/DawidAdamski/kaleta#optional-forecasting';
/** How long a change of account or horizon waits before it runs. */
const DEBOUNCE_MS = 300;
/** The select's stand-in for "all accounts": Quasar reads `null` as no choice. */
const ALL = 0;
/**
 * The history the chart draws (artboard `3a`: about three months before today),
 * so the prediction takes the right third of it. The model still learns from
 * all of it, and the eyebrow says how much that was.
 */
const CHART_HISTORY_DAYS = 92;

const settings = useAnswer(() => api.GET('/api/v1/forecast/settings'));
const account = ref(ALL);
const horizon = ref<Horizon>(60);
const preset = ref<Preset>('baseline');
const scenarios = ref<Scenario[]>([]);

const view = shallowRef<View | null>(null);
/** What the last run was asked: the chart answers these, whatever the controls say now. */
const lastRun = ref<{ account: number; horizon: Horizon } | null>(null);
const running = ref(false);
const outcome = ref<'shown' | 'insufficient' | 'failed' | 'unavailable' | null>(null);
const formOpen = ref(false);

const prophet = computed(() => settings.value.value?.forecaster_model === 'prophet');
const accountOptions = computed(() => [
  { value: ALL, label: t('forecast.all_accounts') },
  ...(settings.value.value?.accounts ?? []).map((a) => ({ value: a.id, label: a.name })),
]);
const HORIZON_NAMES: Readonly<Record<number, MessageKey>> = {
  30: 'forecast.days_30',
  60: 'forecast.days_60',
  90: 'forecast.days_90',
};
const horizonOptions = computed(() =>
  (settings.value.value?.horizons ?? []).map((days) => {
    const name = HORIZON_NAMES[days];
    return { value: days, label: name === undefined ? String(days) : t(name) };
  }),
);
const presetOptions: { value: Preset; label: string }[] = [
  { value: 'conservative', label: t('forecast.preset_conservative') },
  { value: 'baseline', label: t('forecast.preset_baseline') },
  { value: 'optimistic', label: t('forecast.preset_optimistic') },
];

const controlsMatch = computed(
  () => lastRun.value?.account === account.value && lastRun.value.horizon === horizon.value,
);
/** Prophet asks before spending a run; the naive model's run follows within the pause. */
const stale = computed(() => prophet.value && !running.value && !controlsMatch.value);

const status = computed(() => {
  if (running.value)
    return t(prophet.value ? 'forecast.running_prophet' : 'forecast.running_naive');
  if (stale.value) return t('forecast.stale_hint');
  switch (outcome.value) {
    case 'shown':
      return view.value === null
        ? ''
        : t('forecast.status_running', {
            account: accountName(view.value),
            days: view.value.history_days,
            horizon: view.value.horizon_days,
          });
    case 'insufficient':
      return t('forecast.insufficient');
    case 'failed':
      return t('forecast.failed');
    case 'unavailable':
      return t('forecast.unavailable');
    default:
      return '';
  }
});

/** The server names a real account; "all accounts" is said in the page's language. */
function accountName(answer: View): string {
  return answer.account_id === null ? t('forecast.all_accounts') : answer.account_name;
}

let latest = 0;

/**
 * Ask for the forecast. `full` is a new run of the account and horizon on the
 * controls, with the skeleton; otherwise the last run again with the preset and
 * what-ifs as they are now, which the server answers from the run it has. Only the
 * answer to the latest question counts.
 */
async function ask(full: boolean): Promise<void> {
  if (full) lastRun.value = { account: account.value, horizon: horizon.value };
  const run = lastRun.value;
  if (run === null) return;
  latest += 1;
  const mine = latest;
  if (full) running.value = true;
  let unavailable = false;
  const { data } = await api.POST('/api/v1/forecast/view', {
    body: {
      account_id: run.account === ALL ? null : run.account,
      horizon_days: run.horizon,
      preset: preset.value,
      scenarios: scenarios.value,
      shown_history_days: CHART_HISTORY_DAYS,
    },
    middleware: [onRefusal('forecast_unavailable', () => (unavailable = true))],
  });
  if (mine !== latest) return;
  running.value = false;
  view.value = data ?? null;
  if (data === undefined) outcome.value = unavailable ? 'unavailable' : 'failed';
  else outcome.value = data.insufficient_data ? 'insufficient' : 'shown';
}

let pause: ReturnType<typeof setTimeout> | undefined;
function runSoon(): void {
  clearTimeout(pause);
  pause = setTimeout(() => void ask(true), DEBOUNCE_MS);
}

/** Pressing it again for the run already out would only queue the same seconds twice. */
function rerun(): void {
  if (running.value && controlsMatch.value) return;
  clearTimeout(pause);
  void ask(true);
}

/** One write at a time, so that the last change is also the last one kept. */
let writes: Promise<unknown> = Promise.resolve();
function keep(): void {
  const body: Settings = {
    account_id: account.value === ALL ? null : account.value,
    horizon_days: horizon.value,
    preset: preset.value,
    scenarios: scenarios.value,
  };
  writes = writes.then(() => api.PUT('/api/v1/forecast/settings', { body }));
}

watch(
  () => settings.value.value,
  (loaded, before) => {
    if (loaded === null || before !== null) return;
    account.value = loaded.settings.account_id ?? ALL;
    horizon.value = loaded.settings.horizon_days;
    preset.value = loaded.settings.preset;
    scenarios.value = [...loaded.settings.scenarios];
    void ask(true);
  },
);

function onControls(): void {
  keep();
  if (!prophet.value) runSoon();
}

function onPreset(): void {
  keep();
  void ask(false);
}

function added(stored: Settings): void {
  scenarios.value = [...stored.scenarios];
  void ask(false);
}

function remove(index: number): void {
  scenarios.value = scenarios.value.filter((_, at) => at !== index);
  keep();
  void ask(false);
}

function plainOrDash(amount: string | null): string {
  return amount === null ? '—' : plainText(amount);
}

const kpis = computed(() => (outcome.value === 'shown' ? (view.value?.kpis ?? null) : null));
const shown = computed(() => (outcome.value === 'shown' ? view.value : null));
const build = computed(() => {
  const current = shown.value;
  return (colours: ChartColours) => (current === null ? {} : forecastChartOption(current, colours));
});
</script>

<template>
  <load-failed
    v-if="settings.value.value === null && settings.failed.value"
    @retry="settings.reload"
  />
  <div v-else-if="settings.value.value !== null" class="forecast-screen">
    <div class="forecast-title-row">
      <div class="forecast-title k-forecast-title">
        <div class="k-eyebrow k-page-eyebrow" data-page-eyebrow>{{ status }}</div>
        <h2 class="k-page-title spa-text-title">{{ t('forecast.title') }}</h2>
      </div>
      <div class="forecast-controls">
        <q-select
          v-model="account"
          class="k-select-pill k-select-pill--square forecast-account"
          :options="accountOptions"
          emit-value
          map-options
          dense
          options-dense
          borderless
          dropdown-icon="expand_more"
          :aria-label="t('forecast.account')"
          @update:model-value="onControls"
        />
        <q-btn-toggle
          v-model="horizon"
          class="k-segment k-mono forecast-segment"
          :options="horizonOptions"
          dense
          unelevated
          no-caps
          toggle-text-color="info"
          role="group"
          :aria-label="t('forecast.horizon')"
          @update:model-value="onControls"
        />
        <!-- Artboard 3a draws the presets beside the naive footnote, but only Prophet's
             presets differ (they read its interval); under the naive model all three
             would draw the same line, so KAL-FCT-009 keeps them hidden there. -->
        <q-btn-toggle
          v-if="prophet"
          v-model="preset"
          class="k-segment forecast-segment"
          :options="presetOptions"
          dense
          unelevated
          no-caps
          toggle-text-color="info"
          role="group"
          @update:model-value="onPreset"
        />
        <!-- Only for Prophet, which waits for it (KAL-FCT-012); under the naive model
             every change runs again by itself, so there is nothing to press. -->
        <q-btn
          v-if="prophet"
          class="k-title-action"
          :flat="!stale"
          no-caps
          dense
          icon="refresh"
          :label="t('forecast.rerun')"
          :loading="running"
          @click="rerun"
        />
      </div>
    </div>

    <template v-if="running">
      <div class="forecast-kpis">
        <q-skeleton v-for="n in 4" :key="n" class="k-skeleton forecast-kpi-skeleton" />
      </div>
      <q-card class="k-surface k-card-feature forecast-card">
        <q-skeleton class="k-skeleton forecast-chart-skeleton" />
      </q-card>
    </template>

    <template v-else-if="shown !== null && kpis !== null">
      <div class="forecast-kpis k-forecast-kpis">
        <div
          class="k-stat-card"
          data-kpi="balance_today"
          :data-as-of="t('forecast.kpi_at_date', { date: fullDate(kpis.balance_date ?? '') })"
        >
          <div class="k-eyebrow">{{ t('forecast.kpi_balance_today') }}</div>
          <div class="k-stat-figure">
            {{ plainOrDash(kpis.balance_today) }}
            <q-tooltip v-if="kpis.balance_date">{{
              t('forecast.kpi_at_date', { date: fullDate(kpis.balance_date) })
            }}</q-tooltip>
          </div>
        </div>
        <div
          class="k-stat-card"
          data-kpi="predicted"
          :data-as-of="t('forecast.kpi_at_date', { date: fullDate(kpis.horizon_date ?? '') })"
        >
          <div class="k-eyebrow">
            {{ t('forecast.kpi_predicted_in', { days: shown.horizon_days }) }}
          </div>
          <div class="k-stat-figure">
            {{ plainOrDash(kpis.predicted) }}
            <q-tooltip v-if="kpis.horizon_date">{{
              t('forecast.kpi_at_date', { date: fullDate(kpis.horizon_date) })
            }}</q-tooltip>
          </div>
        </div>
        <!-- The predicted and change figures are read at the horizon the forecast ran
             for, so they say its days; the artboard's "30 days" beside "day 60" is a
             sample that mixes two horizons. -->
        <div class="k-stat-card" data-kpi="change">
          <div class="k-eyebrow">
            {{ t('forecast.kpi_change_over', { days: shown.horizon_days }) }}
          </div>
          <div
            class="k-stat-figure"
            :class="kpis.change === null ? 'k-muted' : netTone(kpis.change)"
          >
            {{ signedPlainText(kpis.change) }}
          </div>
        </div>
        <div
          class="k-stat-card"
          data-kpi="confidence"
          :data-as-of="t('forecast.kpi_confidence_hint')"
        >
          <div class="k-eyebrow">
            {{ t('forecast.kpi_confidence_at', { days: shown.horizon_days }) }}
          </div>
          <div class="k-stat-figure">
            {{ confidenceText(kpis.confidence) }}
            <q-tooltip>{{ t('forecast.kpi_confidence_hint') }}</q-tooltip>
          </div>
        </div>
      </div>

      <q-card class="k-surface k-card-feature forecast-card">
        <div class="forecast-card-head k-forecast-card-head">
          <div>
            <div class="k-card-title">
              {{ t('forecast.chart_title_account', { account: accountName(shown) }) }}
            </div>
            <div
              v-if="shown.forecaster_model === 'naive'"
              class="forecast-footnote k-chart-footnote"
            >
              <q-icon name="info" class="k-warm-accent" size="15px" />
              <!-- The link follows the sentence after a word space, as drawn. -->
              <span class="k-ink-2"
                >{{ t('forecast.fallback_footnote') }}
                <a :href="PROPHET_DOCS_URL" target="_blank" rel="noopener">{{
                  t('forecast.fallback_docs_link')
                }}</a></span
              >
            </div>
          </div>
          <div class="forecast-legend">
            <span class="k-chart-key k-chart-key--line">{{ t('forecast.actual') }}</span>
            <span class="k-chart-key k-chart-key--dash">{{ t('forecast.predicted') }}</span>
            <span class="k-chart-key k-chart-key--band">{{ t('forecast.confidence_band') }}</span>
            <span v-if="shown.baseline.length > 0" class="k-chart-key k-chart-key--dot">{{
              t('forecast.baseline_reference')
            }}</span>
          </div>
        </div>
        <div class="forecast-chart">
          <e-chart :build="build" :name="t('forecast.chart_label')" />
        </div>
        <div class="k-sentence-foot forecast-scenarios">
          <span class="k-rail-eyebrow">{{ t('forecast.scenarios_title') }}</span>
          <span v-if="scenarios.length === 0" class="k-muted spa-text-small">{{
            t('forecast.scenarios_empty')
          }}</span>
          <span
            v-for="(scenario, index) in scenarios"
            :key="`${index}-${scenario.label}`"
            class="k-filter-chip forecast-scenario"
            :class="
              Number(scenario.amount) < 0 ? 'forecast-scenario--out' : 'forecast-scenario--in'
            "
          >
            <q-icon name="bolt" size="15px" />
            <span
              >{{ scenario.label }} · {{ fullDate(scenario.date) }} ·
              <span class="k-mono">{{ signedMoneyText(scenario.amount) }}</span></span
            >
            <q-btn
              flat
              round
              dense
              size="xs"
              icon="close"
              class="forecast-scenario-close"
              :aria-label="t('forecast.scenario_remove', { label: scenario.label })"
              @click="remove(index)"
            />
          </span>
          <span
            class="k-filter-chip k-filter-chip--empty"
            role="button"
            tabindex="0"
            @click="formOpen = true"
            @keydown.enter.prevent="formOpen = true"
            @keydown.space.prevent="formOpen = true"
          >
            <q-icon name="add" size="15px" />
            <span>{{ t('forecast.scenario_add') }}</span>
          </span>
        </div>
      </q-card>

      <div class="forecast-tables">
        <q-card class="k-surface k-card-wide forecast-table">
          <div class="k-card-title k-card-title--sm k-forecast-card-title">
            {{ t('forecast.upcoming_14') }}
          </div>
          <div class="k-muted spa-text-small forecast-table-hint forecast-table-hint--upcoming">
            {{ t('forecast.upcoming_14_hint') }}
          </div>
          <div class="k-forecast-head k-cols-upcoming">
            <span>{{ t('common.date') }}</span>
            <span class="forecast-right">{{ t('forecast.predicted') }}</span>
            <span class="forecast-right">{{ t('forecast.lower_ci') }}</span>
            <span class="forecast-right">{{ t('forecast.upper_ci') }}</span>
          </div>
          <div
            v-for="point in shown.upcoming"
            :key="point.date"
            class="k-forecast-row k-cols-upcoming"
          >
            <span class="k-mono k-muted">{{ dayMonth(point.date) }}</span>
            <span class="k-mono k-ink forecast-right">{{ plainText(point.value) }}</span>
            <span class="k-mono k-muted forecast-right">{{ plainText(point.lower) }}</span>
            <span class="k-mono k-muted forecast-right">{{ plainText(point.upper) }}</span>
          </div>
        </q-card>
        <q-card class="k-surface k-card-wide forecast-table">
          <div class="k-card-title k-card-title--sm k-forecast-card-title">
            {{ t('forecast.planned_in_period') }}
          </div>
          <div class="k-muted spa-text-small forecast-table-hint">
            {{ t('forecast.planned_in_period_hint') }}
          </div>
          <div v-if="shown.planned.length === 0" class="k-muted spa-text-body">
            {{ t('forecast.planned_none') }}
          </div>
          <template v-else>
            <div class="k-forecast-head k-cols-planned">
              <span>{{ t('common.date') }}</span>
              <span>{{ t('planned.name') }}</span>
              <span>{{ t('common.category') }}</span>
              <span class="forecast-right">{{ t('common.amount') }}</span>
            </div>
            <div
              v-for="(item, index) in shown.planned"
              :key="`${item.date}-${index}`"
              class="k-forecast-row k-forecast-row--roomy k-cols-planned"
            >
              <span class="k-mono k-muted spa-text-small">{{ dayMonth(item.date) }}</span>
              <span class="k-ink forecast-truncate">{{ item.name }}</span>
              <span class="k-muted forecast-truncate">{{ item.category_name ?? '—' }}</span>
              <!-- A hyphen minus, not the artboard's U+2212: every figure of the app is written
                   by money.ts (the ledger, the budgets, the calendar), and one screen with
                   another minus would read as another kind of number. -->
              <span class="k-mono forecast-right" :class="netTone(item.signed_amount)">{{
                signedFiguresText(item.signed_amount)
              }}</span>
            </div>
          </template>
        </q-card>
      </div>
    </template>

    <q-card v-else-if="outcome === 'unavailable'" class="k-surface k-card-feature" role="alert">
      <div class="k-card-title">{{ t('forecast.unavailable') }}</div>
    </q-card>

    <scenario-form
      v-model="formOpen"
      :default-date="view?.default_scenario_date ?? ''"
      @added="added"
    />
  </div>
</template>

<style scoped>
.forecast-screen {
  display: flex;
  flex-direction: column;
  gap: 22px;
}
.forecast-title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
}
.forecast-title {
  min-width: 0;
}
.forecast-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.forecast-account :deep(.q-field__control) {
  border-radius: 8px;
  padding: 0 13px;
}
.forecast-account :deep(.q-field__native) {
  color: var(--k-ink);
}
/* Artboard `3a` sets its segments on paper with a hairline, where the
   shared one sits sunken on the page. */
.forecast-segment {
  background: var(--k-surface);
  border: 1px solid var(--k-border);
}
/* `3a` pads each option 5px 11px, one pixel narrower than the shared segment. */
.forecast-segment :deep(.q-btn) {
  padding: 0 11px;
}
.forecast-card,
.forecast-table {
  border-radius: 12px;
}
.forecast-scenario {
  gap: 7px;
  cursor: default;
}
.forecast-scenario--in {
  background: var(--k-income-soft);
  color: var(--k-income-ink);
}
.forecast-scenario--in .forecast-scenario-close {
  color: var(--k-income);
}
.forecast-scenario--out {
  background: var(--k-error-soft);
  color: var(--k-error-ink);
}
.forecast-scenario--out .forecast-scenario-close {
  color: var(--k-expense);
}
.forecast-scenario-close {
  margin: -4px -6px -4px -2px;
}
.forecast-kpis {
  display: flex;
  flex-wrap: wrap;
  align-items: stretch;
  gap: 18px;
}
.forecast-kpis > * {
  flex: 1;
  min-width: 13rem;
}
.forecast-kpi-skeleton {
  height: 96px;
  border-radius: 12px;
}
.forecast-chart-skeleton {
  height: 384px;
  border-radius: 12px;
}
.forecast-card-head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 24px;
}
.forecast-footnote {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 7px;
  margin-top: 5px;
}
.forecast-footnote a {
  text-decoration: none;
}
.forecast-legend {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 16px;
}
.forecast-chart {
  height: 300px;
  margin-top: 4px;
}
/* Artboard `3a` sets 18px above the chips; the shared foot has 16. */
.forecast-scenarios {
  padding-top: 18px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}
.forecast-scenarios .k-rail-eyebrow {
  margin-right: 4px;
}
.forecast-tables {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 20px;
}
/* The artboard's two cards differ by a pixel: 5 under "Next 14 days", 4 under the other. */
.forecast-table-hint {
  margin: 4px 0 14px;
}
.forecast-table-hint--upcoming {
  margin-top: 5px;
}
.forecast-right {
  text-align: right;
}
.forecast-truncate {
  white-space: nowrap;
}
@media (max-width: 767.98px) {
  .forecast-tables {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>

<style>
/* The forecast takes the wide page of the old one (`page_layout(wide=True)`). */
.spa-page:has(.forecast-screen) {
  max-width: 96rem;
}
</style>
