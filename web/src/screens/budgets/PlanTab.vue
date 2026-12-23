<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The Plan tab (artboard `2c`): year chips, copy-forward, and the annual grid.
 *
 * The page's year is the one planned; ticked earlier years add their spending under
 * it. Ticking a chip moves the page's year to the latest one ticked, as the API answers.
 */
import { Notify } from 'quasar';
import { nextTick, ref, shallowRef, watch } from 'vue';
import { api } from '../../api/client';
import ConfirmDialog from '../../components/ConfirmDialog.vue';
import LoadFailed from '../../components/LoadFailed.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { monthShort, MONTHS } from './budgetText';
import PlanCellDialog, { type CellTarget } from './PlanCellDialog.vue';
import PlanGrid from './PlanGrid.vue';
import PlanYearDialog, { type YearTarget } from './PlanYearDialog.vue';

type Grid = components['schemas']['BudgetPlanResponse'];
type Row = components['schemas']['BudgetPlanRow'];

const props = defineProps<{
  year: number;
  month: number;
  version: number;
  focus: { readonly categoryId: number; readonly month: number } | null;
}>();
const emit = defineEmits<{ year: [planned: number]; changed: [] }>();

/** The years ticked, oldest first; the page keeps them (`BudgetsScreen`). */
const years = defineModel<number[]>('years', { required: true });

const grid = shallowRef<Grid | null>(null);
const failed = ref(false);
const copyTarget = ref(props.month);
let asked = 0;
let aimedFor = '';

async function load(): Promise<void> {
  asked += 1;
  const mine = asked;
  const { data } = await api.GET('/api/v1/budgets/plan', {
    params: { query: { years: years.value, month: props.month } },
  });
  if (mine !== asked) return;
  failed.value = data === undefined;
  if (data === undefined) return;
  grid.value = data;
  // A new month or year on the page aims copy-forward again; a reload after a save does not.
  const aim = `${data.edit_year}-${props.month}`;
  if (aim !== aimedFor) copyTarget.value = data.copy_target_month;
  aimedFor = aim;
  if (data.edit_year !== props.year) emit('year', data.edit_year);
  await nextTick();
  applyFocus();
}
watch([years, () => props.month, () => props.version], load, { immediate: true });

function toggle(chip: number): void {
  const on = years.value.includes(chip);
  if (on && years.value.length === 1) return;
  years.value = on
    ? years.value.filter((one) => one !== chip)
    : [...years.value, chip].sort((a, b) => a - b);
}

async function changed(): Promise<void> {
  await load();
  emit('changed');
}

// ── Copy forward ────────────────────────────────────────────────────────────
const copying = ref(false);
async function copyForward(): Promise<void> {
  if (grid.value === null || copying.value) return;
  copying.value = true;
  const { data } = await api.POST('/api/v1/budgets/copy-previous', {
    body: { year: grid.value.edit_year, month: copyTarget.value, overwrite: false },
  });
  copying.value = false;
  if (data === undefined) return;
  Notify.create(
    data.written === 0
      ? { type: 'info', message: t('budget_plan.copy_forward_nothing') }
      : { type: 'positive', message: t('budget_plan.copy_forward_done', { count: data.written }) },
  );
  await changed();
}

// ── The cell the Realization tab's pencil aimed at ──────────────────────────
let focused: object | null = null;
function applyFocus(): void {
  const wanted = props.focus;
  if (wanted === null || wanted === focused) return;
  const cell = document.querySelector<HTMLElement>(
    `[data-plan-cell="${wanted.categoryId}-${wanted.month}"]`,
  );
  if (cell === null) return;
  focused = wanted;
  cell.scrollIntoView({ block: 'center', inline: 'center' });
  cell.focus({ preventScroll: true });
}
watch(
  () => props.focus,
  async () => {
    await nextTick();
    applyFocus();
  },
);

// ── Dialogs ────────────────────────────────────────────────────────────────
const cell = shallowRef<CellTarget | null>(null);
const cellOpen = ref(false);
const yearTarget = shallowRef<YearTarget | null>(null);
const yearOpen = ref(false);
const clearing = shallowRef<Row | null>(null);
const clearOpen = ref(false);

function openCell(row: Row, month: number): void {
  if (grid.value === null) return;
  const planned = row.months[month - 1]?.planned ?? null;
  cell.value = {
    categoryId: row.category_id,
    name: row.name,
    year: grid.value.edit_year,
    month,
    planned,
  };
  cellOpen.value = true;
}

function openYear(row: Row, mode: YearTarget['mode']): void {
  if (grid.value === null) return;
  yearTarget.value = {
    categoryId: row.category_id,
    name: row.name,
    year: grid.value.edit_year,
    mode,
    amount: mode === 'months' ? (row.uniform_monthly ?? '0') : row.total_planned,
  };
  yearOpen.value = true;
}

function askClear(row: Row): void {
  clearing.value = row;
  clearOpen.value = true;
}

async function clear(): Promise<void> {
  const row = clearing.value;
  if (row === null || grid.value === null) return;
  const { response } = await api.DELETE('/api/v1/budgets/plan/{category_id}/{year}', {
    params: { path: { category_id: row.category_id, year: grid.value.edit_year } },
  });
  if (response.ok || response.status === 404) await changed();
}

const copyOptions = MONTHS.map((value) => ({ value, label: monthShort(value) }));
</script>

<template>
  <div class="plan">
    <div class="plan-head">
      <div class="plan-title">
        <div class="k-eyebrow k-page-eyebrow" data-page-eyebrow>
          {{ t('budget_plan.help_text') }}
          <q-tooltip>{{ t('budget_plan.help_text_more') }}</q-tooltip>
        </div>
        <h3 class="k-page-title spa-text-title">{{ t('budget_plan.title') }}</h3>
      </div>
      <div class="plan-years">
        <span class="k-muted-strong spa-text-small">{{ t('budget_plan.years_label') }}</span>
        <div class="plan-chips">
          <q-btn
            v-for="chip in grid?.chip_years ?? years"
            :key="chip"
            flat
            dense
            no-caps
            :label="String(chip)"
            :class="years.includes(chip) ? 'k-year-chip k-year-chip--on' : 'k-year-chip'"
            @click="toggle(chip)"
          />
        </div>
      </div>
    </div>

    <div class="plan-copy">
      <span class="k-muted spa-text-small">{{ t('budget_plan.copy_forward_into') }}</span>
      <q-select
        v-model="copyTarget"
        :options="copyOptions"
        emit-value
        map-options
        dense
        options-dense
        borderless
        dropdown-icon="expand_more"
        class="k-select-pill k-select-pill--square plan-copy-month"
        :aria-label="t('budget_plan.copy_forward_into')"
      />
      <q-btn
        flat
        dense
        no-caps
        icon="content_copy"
        class="k-btn-ink"
        :label="t('budget_plan.copy_from')"
        :loading="copying"
        @click="copyForward"
      />
    </div>

    <load-failed v-if="grid === null && failed" @retry="load" />
    <plan-grid
      v-else-if="grid !== null"
      :grid="grid"
      @cell="openCell"
      @months="(row) => openYear(row, 'months')"
      @yearly="(row) => openYear(row, 'yearly')"
      @clear="askClear"
    />
  </div>

  <plan-cell-dialog v-model="cellOpen" :target="cell" @changed="changed" />
  <plan-year-dialog v-model="yearOpen" :target="yearTarget" @changed="changed" />
  <confirm-dialog
    v-model="clearOpen"
    :question="t('budget_plan.clear_all_confirm', { category: clearing?.name ?? '' })"
    :action="{ label: t('budget_plan.clear_all'), icon: 'delete_sweep' }"
    @confirm="clear"
  />
</template>

<style scoped>
.plan {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.plan-head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 24px;
}
.plan-title {
  min-width: 0;
  flex-shrink: 1;
}
.plan-years {
  display: flex;
  align-items: center;
  gap: 14px;
}
.plan-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.plan-copy {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}
.plan-copy-month {
  width: 144px;
}
</style>
