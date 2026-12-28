<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Budgets: Overview (a range's budget against spending), Realization (one month's
 * pace, artboard `2b`) and Plan (the annual grid, `2c`). Realization and Plan look at
 * one month and year, chosen on the tab row (Plan: by its year chips); the address
 * names the open tab, and Alt+1, Alt+2 and Alt+3 open them in turn.
 *
 * One title block heads every tab: "Budgets". On Plan it takes the plan's eyebrow and
 * the year chips where the other tabs have the elapsed month and Edit budgets, so the
 * artboard's head of `2c` stands once, above the tabs, and no second title under them.
 */
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { api } from '../../api/client';
import { useAnswer } from '../../api/list';
import LoadFailed from '../../components/LoadFailed.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { monthName } from './budgetText';
import MonthBudgetsDialog from './MonthBudgetsDialog.vue';
import OverviewTab from './OverviewTab.vue';
import PlanTab from './PlanTab.vue';
import PlanYears from './PlanYears.vue';
import RealizationTab from './RealizationTab.vue';
import TabControls, { type Grouping, type RangeKey } from './TabControls.vue';

type Realization = components['schemas']['BudgetRealizationResponse'];
type Summary = components['schemas']['BudgetSummaryResponse'];
type TabKey = 'overview' | 'realization' | 'plan';

/** In the order they stand, which is also the order of Alt+1, Alt+2 and Alt+3. */
const TABS: readonly TabKey[] = ['overview', 'realization', 'plan'];

const route = useRoute();
const router = useRouter();
const tab = computed<TabKey>(() => TABS.find((key) => key === route.query.tab) ?? 'realization');

function openTab(key: TabKey): void {
  if (key !== tab.value) void router.replace({ query: { ...route.query, tab: key } });
}

// ── The month both Realization and Plan look at ─────────────────────────────
const period = useAnswer(() => api.GET('/api/v1/budgets/period'));
const year = ref<number | null>(null);
const month = ref<number | null>(null);
const grouping = ref<Grouping>('flat');
/** The years the Plan tab shows: the page's, and earlier ones ticked as reference. */
const planYears = ref<number[]>([]);
/** The years the API offers a chip for; until the grid answers, the ones ticked. */
const chipYears = ref<number[]>([]);
watch(period.value, (now) => {
  if (now === null || year.value !== null) return;
  year.value = now.year;
  month.value = now.month;
});
// A later year cannot be a reference under the one planned: moving the page's year
// keeps the earlier ticked years and drops the later ones.
watch(year, (planned) => {
  if (planned === null || planYears.value.at(-1) === planned) return;
  planYears.value = [...planYears.value.filter((one) => one < planned), planned];
});

const realization = shallowRef<Realization | null>(null);
const realizationFailed = ref(false);
let asked = 0;

async function loadRealization(): Promise<void> {
  if (year.value === null || month.value === null) return;
  asked += 1;
  const mine = asked;
  const { data } = await api.GET('/api/v1/budgets/realization', {
    params: { query: { year: year.value, month: month.value } },
  });
  if (mine !== asked) return;
  realizationFailed.value = data === undefined;
  if (data !== undefined) realization.value = data;
}
watch([year, month], loadRealization);

/** "July 2026 · Month is 10% elapsed": the tick every pace bar stands at, said once. */
const eyebrow = computed(() => {
  if (year.value === null || month.value === null) return '';
  const shown = `${monthName(month.value)} ${year.value}`;
  const first = realization.value?.categories[0];
  if (first === undefined) return shown;
  const pct = first.elapsed_pct.toFixed(0);
  return `${shown} · ${t('budgets.realization.elapsed_hint', { pct })}`;
});

// ── Overview ────────────────────────────────────────────────────────────────
const rangeKey = ref<RangeKey>('this_month');
const summary = shallowRef<Summary | null>(null);
let summaryAsked = 0;

async function loadSummary(): Promise<void> {
  summaryAsked += 1;
  const mine = summaryAsked;
  const { data } = await api.GET('/api/v1/budgets/summary', {
    params: { query: { range: rangeKey.value } },
  });
  if (mine === summaryAsked && data !== undefined) summary.value = data;
}
watch(
  [tab, rangeKey],
  () => {
    if (tab.value === 'overview') void loadSummary();
  },
  { immediate: true },
);

/** After a save in the month's dialog: what it changed shows on every tab. */
function budgetsChanged(): void {
  void loadRealization();
  if (summary.value !== null) void loadSummary();
  planVersion.value += 1;
}

// ── Plan ────────────────────────────────────────────────────────────────────
const planVersion = ref(0);
/** The amount a Realization row's pencil asked to focus on the Plan tab. */
const focus = shallowRef<{ readonly categoryId: number; readonly month: number } | null>(null);

function editInPlan(categoryId: number): void {
  if (month.value === null) return;
  focus.value = { categoryId, month: month.value };
  openTab('plan');
}

const dialogOpen = ref(false);

/** Alt and a digit, on the physical key: on macOS Alt+1 types "¡". */
function onKey(event: KeyboardEvent): void {
  const target = event.target;
  if (target instanceof HTMLElement && target.closest('input, textarea, select')) return;
  const digit = /^Digit([1-3])$/.exec(event.code)?.[1];
  if (!event.altKey || event.ctrlKey || event.metaKey || digit === undefined) return;
  const key = TABS[Number(digit) - 1];
  if (key === undefined) return;
  event.preventDefault();
  openTab(key);
}
onMounted(() => document.addEventListener('keydown', onKey));
onBeforeUnmount(() => document.removeEventListener('keydown', onKey));
</script>

<template>
  <load-failed v-if="period.value.value === null && period.failed.value" @retry="period.reload" />
  <div v-else class="budgets-screen" :class="{ 'budgets-screen--plan': tab === 'plan' }">
    <div class="k-budgets-head budgets-head">
      <div class="budgets-title">
        <div v-if="tab === 'plan'" class="k-eyebrow k-page-eyebrow" data-page-eyebrow>
          {{ t('budget_plan.help_text') }}
          <q-tooltip>{{ t('budget_plan.help_text_more') }}</q-tooltip>
        </div>
        <div v-else class="k-eyebrow k-page-eyebrow" data-page-eyebrow>{{ eyebrow }}</div>
        <h2 class="k-page-title spa-text-title">{{ t('budgets.title') }}</h2>
      </div>
      <plan-years
        v-if="tab === 'plan'"
        v-model:years="planYears"
        :chips="chipYears.length ? chipYears : planYears"
      />
      <q-btn
        v-else
        flat
        no-caps
        dense
        class="k-title-action k-title-action--ink"
        icon="edit"
        :label="t('budgets.edit')"
        :disable="year === null"
        @click="dialogOpen = true"
      />
    </div>

    <div class="k-tab-row budgets-tab-row">
      <q-tabs
        :model-value="tab"
        dense
        no-caps
        align="left"
        indicator-color="transparent"
        class="k-tabs"
        @update:model-value="openTab"
      >
        <q-tab name="overview" icon="bar_chart" :label="t('budgets.tab_overview')" />
        <q-tab name="realization" icon="track_changes" :label="t('budgets.tab_realization')" />
        <q-tab name="plan" icon="edit_note" :label="t('budgets.tab_plan')" />
      </q-tabs>
      <div class="spa-grow" />
      <tab-controls
        v-if="year !== null && month !== null"
        v-model:year="year"
        v-model:month="month"
        v-model:grouping="grouping"
        v-model:range-key="rangeKey"
        :tab="tab"
        :years="period.value.value?.years ?? []"
        :summary="summary"
      />
    </div>

    <q-tab-panels :model-value="tab" keep-alive class="budgets-panels">
      <q-tab-panel name="overview" class="budgets-panel">
        <overview-tab :summary="summary" />
      </q-tab-panel>
      <q-tab-panel name="realization" class="budgets-panel">
        <load-failed v-if="realization === null && realizationFailed" @retry="loadRealization" />
        <realization-tab
          v-else-if="realization !== null"
          :realization="realization"
          :grouping="grouping"
          @edit="editInPlan"
          @create="dialogOpen = true"
        />
      </q-tab-panel>
      <q-tab-panel name="plan" class="budgets-panel">
        <plan-tab
          v-if="year !== null && month !== null && planYears.length"
          :years="planYears"
          :year="year"
          :month="month"
          :version="planVersion"
          :focus="focus"
          @year="(planned) => (year = planned)"
          @chips="(offered) => (chipYears = offered)"
          @changed="budgetsChanged"
        />
      </q-tab-panel>
    </q-tab-panels>
  </div>

  <month-budgets-dialog
    v-if="year !== null && month !== null"
    v-model="dialogOpen"
    :year="year"
    :month="month"
    @changed="budgetsChanged"
  />
</template>

<style scoped>
.budgets-screen {
  display: flex;
  flex-direction: column;
  gap: 22px;
}
.budgets-head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
}
.budgets-title {
  min-width: 0;
}
.budgets-tab-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0 16px;
}
.budgets-panels {
  background: transparent;
}
.budgets-panel {
  padding: 0;
}
</style>

<style>
/* The page is as wide as the old one (`page_layout(wide=True)`). */
.spa-page:has(.budgets-screen) {
  max-width: 96rem;
}
/* The Plan tab's sides are 32px (artboard `2c`), the theme's `.k-page--tight`; the
   page column is the shell's, so the screen asks for it from here. A phone keeps
   the page's own 20px. */
@media (min-width: 768px) {
  .spa-page:has(.budgets-screen--plan) {
    padding-left: 32px;
    padding-right: 32px;
  }
}
</style>
