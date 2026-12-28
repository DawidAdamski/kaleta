<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The year's plan: income, fixed and variable lines beside the rows other pages own.
 * Apply shows what it would change in the monthly budgets, and writes once confirmed.
 * Every figure and every rule is the API's; the page only keeps what is being typed.
 */
import { Notify } from 'quasar';
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue';
import { api } from '../../../api/client';
import { useAnswer, useList } from '../../../api/list';
import { useFieldErrors } from '../../../components/fieldErrors';
import LoadFailed from '../../../components/LoadFailed.vue';
import PageTitle from '../../../components/PageTitle.vue';
import type { components } from '../../../generated/api';
import { t, type MessageKey } from '../../../i18n';
import DiffDialog from './DiffDialog.vue';
import {
  edited,
  fieldNames,
  lineField,
  newLine,
  request,
  type EditedPlan,
  type Request,
  type Section,
} from './plan';
import { useLinkTo } from './links';
import PlanLine from './PlanLine.vue';
import PlanSection from './PlanSection.vue';

type Totals = components['schemas']['PlanTotals'];
type Diff = components['schemas']['BudgetDiffResponse'];

const builder = useAnswer(() => api.GET('/api/v1/yearly-plans/builder'));
const { items: categories } = useList(() => api.GET('/api/v1/categories/options'));

const plan = ref<EditedPlan | null>(null);
const totals = shallowRef<Totals | null>(null);
watch(builder.value, (answer) => {
  if (answer === null) return;
  plan.value = edited(answer.plan);
  totals.value = answer.totals;
});

const linkTo = useLinkTo();
const page = ref(true);
const { clear, errorProps } = useFieldErrors(
  () => (plan.value === null ? [] : fieldNames(plan.value)),
  page,
);

const sections: readonly {
  readonly section: Section;
  readonly title: MessageKey;
  readonly hint: MessageKey;
  readonly empty: MessageKey;
  readonly defaultName: MessageKey;
}[] = [
  {
    section: 'income',
    title: 'budget_builder.section_income',
    hint: 'budget_builder.section_income_hint',
    empty: 'budget_builder.income_empty',
    defaultName: 'budget_builder.default_income_name',
  },
  {
    section: 'fixed',
    title: 'budget_builder.section_fixed',
    hint: 'budget_builder.section_fixed_hint',
    empty: 'budget_builder.fixed_empty',
    defaultName: 'budget_builder.default_fixed_name',
  },
  {
    section: 'variable',
    title: 'budget_builder.section_variable',
    hint: 'budget_builder.section_variable_hint',
    empty: 'budget_builder.variable_empty',
    defaultName: 'budget_builder.default_variable_name',
  },
];

function add(section: Section, name: MessageKey): void {
  if (plan.value === null || builder.value.value === null) return;
  if (section === 'variable') {
    const category = builder.value.value.default_category_id;
    if (category === null) {
      Notify.create({ type: 'warning', message: t('budget_builder.need_categories') });
      return;
    }
    plan.value.lines.variable.push(newLine(t(name), category));
    return;
  }
  plan.value.lines[section].push(newLine(t(name)));
}

function remove(section: Section, index: number): void {
  plan.value?.lines[section].splice(index, 1);
}

// ── Totals, as the lines are typed ───────────────────────────────────────────

let latestTotals = 0;
let timer: ReturnType<typeof setTimeout> | undefined;

async function readTotals(body: Request): Promise<void> {
  latestTotals += 1;
  const mine = latestTotals;
  // The totals look at the amounts only; a refused name stays shown until the next Apply.
  clear((name) => name.endsWith('.amount'));
  const { data } = await api.POST('/api/v1/yearly-plans/totals', { body });
  if (mine === latestTotals && data) totals.value = data;
}

/** What the totals depend on: the lines and their amounts, not their names. */
const amounts = computed(() =>
  plan.value === null
    ? ''
    : JSON.stringify(
        (['income', 'fixed', 'variable'] as const).map((s) =>
          plan.value?.lines[s].map((line) => line.amount),
        ),
      ),
);
watch(amounts, (_now, before) => {
  if (before === '' || plan.value === null) return;
  const body = request(plan.value);
  clearTimeout(timer);
  timer = setTimeout(() => void readTotals(body), 300);
});
onBeforeUnmount(() => clearTimeout(timer));

// ── Apply ────────────────────────────────────────────────────────────────────

const diff = shallowRef<Diff | null>(null);
const diffOpen = ref(false);
/** What the open diff was computed from: Confirm applies exactly this. */
let pending: Request | null = null;
const checking = ref(false);
const applying = ref(false);

async function review(): Promise<void> {
  if (plan.value === null || checking.value) return;
  checking.value = true;
  try {
    const body = request(plan.value);
    clear();
    const { data } = await api.POST('/api/v1/yearly-plans/diff', { body });
    if (!data) return;
    if (data.outcome === 'nothing_to_change') {
      Notify.create({ type: 'info', message: t('budget_builder.nothing_to_change') });
    } else if (data.outcome === 'empty_plan') {
      Notify.create({ type: 'warning', message: t('budget_builder.empty_plan') });
    } else {
      pending = body;
      diff.value = data;
      diffOpen.value = true;
    }
  } finally {
    checking.value = false;
  }
}

async function apply(): Promise<void> {
  const body = pending;
  if (body === null || applying.value) return;
  pending = null;
  applying.value = true;
  try {
    clear();
    const { data } = await api.POST('/api/v1/yearly-plans/apply', { body });
    if (!data) return;
    plan.value = edited(data.plan);
    Notify.create({ type: 'positive', message: t('budget_builder.applied') });
  } finally {
    applying.value = false;
  }
}
</script>

<template>
  <load-failed
    v-if="builder.value.value === null && builder.failed.value"
    @retry="builder.reload"
  />
  <div v-else-if="plan !== null && builder.value.value !== null" class="bbd-page">
    <page-title :title="t('budget_builder.title')" :subtitle="t('budget_builder.subtitle')">
      <div class="bbd-year">
        <q-icon name="event" size="1.2rem" color="primary" />
        <span class="k-mono k-ink spa-text-heading">{{ plan.year }}</span>
      </div>
    </page-title>

    <plan-section
      v-for="each in sections"
      :key="each.section"
      ruled
      :title="t(each.title)"
      :hint="t(each.hint)"
      :empty="plan.lines[each.section].length ? undefined : t(each.empty)"
      :pulled="builder.value.value.pulled[each.section] ?? []"
      :total="totals?.[each.section]"
    >
      <template #action>
        <q-btn
          unelevated
          size="sm"
          color="primary"
          icon="add"
          :label="t('budget_builder.add_line')"
          @click="add(each.section, each.defaultName)"
        />
      </template>
      <plan-line
        v-for="(line, index) in plan.lines[each.section]"
        :key="line.key"
        :model-value="line"
        :field="lineField(each.section, index)"
        :categories="each.section === 'income' ? undefined : (categories ?? [])"
        :optional="each.section === 'fixed'"
        :error-props="errorProps"
        @remove="remove(each.section, index)"
      />
    </plan-section>

    <plan-section
      :title="t('budget_builder.reserves_heading')"
      :hint="t('budget_builder.reserves_link_body')"
      :empty="
        builder.value.value.pulled.reserves?.length ? undefined : t('budget_builder.reserves_empty')
      "
      :pulled="builder.value.value.pulled.reserves ?? []"
      :total="builder.value.value.pulled.reserves?.length ? totals?.reserves : undefined"
    >
      <template #title>
        <div class="bbd-reserves-title">
          <q-icon name="savings" size="1.4rem" color="primary" />
          <h3 class="spa-text-heading k-heading">{{ t('budget_builder.reserves_heading') }}</h3>
        </div>
      </template>
      <template #action>
        <q-btn
          flat
          color="primary"
          icon="arrow_forward"
          :label="t('budget_builder.reserves_open')"
          v-bind="linkTo('/wizard/safety-funds')"
        />
      </template>
    </plan-section>

    <div class="bbd-actions">
      <!-- The darker accent: the page ground is lighter than a card's. -->
      <q-btn
        flat
        class="k-accent-text"
        icon="bar_chart"
        :label="t('budget_builder.view_budgets')"
        v-bind="linkTo('/budgets')"
      />
      <q-btn
        unelevated
        size="lg"
        color="primary"
        icon="check_circle"
        :label="t('budget_builder.apply')"
        :loading="checking"
        @click="review"
      />
    </div>
    <diff-dialog v-model="diffOpen" :diff="diff" :year="plan.year" @confirm="apply" />
  </div>
</template>

<style scoped>
.bbd-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.bbd-year {
  display: flex;
  align-items: center;
  gap: 8px;
}
.bbd-reserves-title {
  display: flex;
  align-items: center;
  gap: 12px;
}
.bbd-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 16px;
}
</style>
