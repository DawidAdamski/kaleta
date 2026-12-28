<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Pay yourself a salary: the income of recent complete months, the salary it
 * supports, the buffer it would have left, and the monthly transfer that pays it.
 * Every figure is `/salary/proposal`'s; the page keeps the window, the basis and an
 * amount the member typed. The transfer moves the salary the panel shows, so an amount
 * typed but not applied with "Use this amount" is not what it creates.
 */
import { Notify } from 'quasar';
import { computed, ref, shallowRef, watch } from 'vue';
import { api } from '../../../api/client';
import AmountField from '../../../components/AmountField.vue';
import EChart from '../../../components/EChart.vue';
import type { ChartColours } from '../../../components/charts';
import { useFieldErrors } from '../../../components/fieldErrors';
import LoadFailed from '../../../components/LoadFailed.vue';
import PageTitle from '../../../components/PageTitle.vue';
import type { components } from '../../../generated/api';
import { t, translated } from '../../../i18n';
import { figuresText } from '../../../money';
import { useLinkTo } from '../budget-builder/links';
import { salaryChartOption } from './salaryChart';

type Proposal = components['schemas']['SalaryProposalResponse'];
type Basis = components['schemas']['SalaryBasis'];
type Window = components['schemas']['SalaryWindow'];

const window = ref<Window>(12);
const basis = ref<Basis>('worst');
const override = ref<string | null>(null);

const proposal = shallowRef<Proposal | null>(null);
const failed = ref(false);
let latest = 0;

async function read(): Promise<void> {
  latest += 1;
  const mine = latest;
  const query = {
    window_months: window.value,
    basis: basis.value,
    ...(override.value === null ? {} : { override: override.value }),
  };
  const { data } = await api.GET('/api/v1/salary/proposal', { params: { query } });
  if (mine !== latest) return;
  failed.value = data === undefined;
  if (data !== undefined) proposal.value = data;
}
void read();

/** A new window or basis drops a typed salary: the proposal is the statistic again. */
function choose(): void {
  override.value = null;
  void read();
}

// ── The proposal ────────────────────────────────────────────────────────────

const typed = ref('');
watch(proposal, (now) => {
  if (now !== null) typed.value = now.salary;
});

function useAmount(): void {
  override.value = typed.value;
  void read();
}

const windowOptions = computed(() =>
  (proposal.value?.window_choices ?? [6, 12, 24]).map((months) => ({
    value: months as Window,
    label: t('salary.window_months', { months }),
  })),
);
const basisOptions = computed(() => [
  { value: 'worst' as const, label: t('salary.basis_worst') },
  { value: 'p25' as const, label: t('salary.basis_p25') },
  { value: 'median' as const, label: t('salary.basis_median') },
]);

const chart = computed(() => {
  const answer = proposal.value;
  const texts = {
    income: t('salary.chart_income'),
    salary: t('salary.chart_salary'),
    buffer: t('salary.chart_buffer'),
  };
  return (colours: ChartColours) =>
    salaryChartOption(answer?.projection ?? [], answer?.salary ?? '0', texts, colours);
});

// ── The transfer ─────────────────────────────────────────────────────────────

const name = ref(t('salary.default_plan_name'));
const from = ref<number | null>(null);
const to = ref<number | null>(null);
const start = ref('');
watch(proposal, (now, before) => {
  if (now === null || before !== null) return;
  from.value = now.default_from_account_id;
  to.value = now.default_to_account_id;
  start.value = now.suggested_start;
});
const accountOptions = computed(() =>
  (proposal.value?.accounts ?? []).map((a) => ({ value: a.id, label: a.name })),
);

const page = ref(true);
const { clear, errorProps } = useFieldErrors(
  ['name', 'amount', 'from_account_id', 'to_account_id', 'start_date'] as const,
  page,
);
const creating = ref(false);
/** What the last transfer was made from: the same again would be a second one. */
const created = ref<string | null>(null);
const request = computed(() =>
  JSON.stringify([name.value, proposal.value?.salary, from.value, to.value, start.value]),
);
const linkTo = useLinkTo();

async function create(): Promise<void> {
  const answer = proposal.value;
  if (answer === null || creating.value || created.value === request.value) return;
  if (from.value === null || to.value === null) return;
  creating.value = true;
  try {
    clear();
    const made = request.value;
    const { data } = await api.POST('/api/v1/salary/plans', {
      body: {
        name: name.value,
        amount: answer.salary,
        from_account_id: from.value,
        to_account_id: to.value,
        start_date: start.value,
      },
    });
    if (!data) return;
    created.value = made;
    Notify.create({ type: 'positive', message: t('salary.plan_created') });
  } finally {
    creating.value = false;
  }
}
</script>

<template>
  <load-failed v-if="proposal === null && failed" @retry="read" />
  <div v-else-if="proposal !== null" class="salary">
    <page-title :title="t('salary.title')" :subtitle="t('salary.subtitle')" />

    <q-card flat class="k-surface salary-card salary-window">
      <span class="k-ink spa-text-body spa-strong">{{ t('salary.window') }}</span>
      <q-select
        v-model="window"
        :options="windowOptions"
        emit-value
        map-options
        dense
        outlined
        class="salary-field"
        :aria-label="t('salary.window')"
        @update:model-value="choose"
      />
      <span class="k-muted spa-text-body">{{ t('salary.window_hint') }}</span>
    </q-card>

    <q-card v-if="!proposal.has_enough_history" flat class="k-surface salary-card salary-empty">
      <q-icon name="insights" size="2.5rem" class="k-muted" />
      <h3 class="k-heading spa-text-heading">{{ t('salary.not_enough_heading') }}</h3>
      <p class="k-muted spa-text-body">
        {{
          t('salary.not_enough_body', {
            months: proposal.months.length,
            needed: proposal.required_months,
          })
        }}
      </p>
    </q-card>

    <template v-else>
      <q-card flat class="k-surface salary-card">
        <h3 class="k-heading spa-text-heading">{{ t('salary.variability') }}</h3>
        <div class="salary-kpis">
          <div>
            <div class="k-muted spa-text-body">{{ t('salary.worst_month') }}</div>
            <div class="k-stat-figure k-amount k-amount--out">
              {{ figuresText(proposal.worst) }}
            </div>
          </div>
          <div>
            <div class="k-muted spa-text-body">{{ t('salary.median_month') }}</div>
            <div class="k-stat-figure k-mono k-ink">{{ figuresText(proposal.median) }}</div>
          </div>
          <div>
            <div class="k-muted spa-text-body">{{ t('salary.best_month') }}</div>
            <div class="k-stat-figure k-amount k-amount--in">{{ figuresText(proposal.best) }}</div>
          </div>
          <div>
            <div class="k-muted spa-text-body">{{ t('salary.months_counted') }}</div>
            <div class="k-stat-figure k-mono k-ink">{{ proposal.months.length }}</div>
          </div>
        </div>
        <p v-if="proposal.is_multi_currency" class="k-trend--warn spa-text-body">
          {{ t('salary.multi_currency_warning', { currencies: proposal.currencies.join(', ') }) }}
        </p>
      </q-card>

      <q-card flat class="k-surface salary-card">
        <h3 class="k-heading spa-text-heading">{{ t('salary.proposal') }}</h3>
        <div class="salary-fields">
          <q-select
            v-model="basis"
            :options="basisOptions"
            :label="t('salary.basis')"
            emit-value
            map-options
            dense
            outlined
            class="salary-field"
            @update:model-value="choose"
          />
          <amount-field
            v-model="typed"
            :label="t('salary.monthly_salary')"
            dense
            outlined
            class="salary-field"
            @keyup.enter="useAmount"
          />
          <q-btn outline color="primary" :label="t('salary.apply_override')" @click="useAmount" />
        </div>
        <p class="k-muted spa-text-body salary-summary">
          {{
            t('salary.buffer_summary', {
              salary: figuresText(proposal.salary),
              buffer: figuresText(proposal.final_buffer),
              months: proposal.projection.length,
            })
          }}
        </p>
      </q-card>

      <q-card flat class="k-surface salary-card">
        <h3 class="k-heading spa-text-heading">{{ t('salary.buffer_projection') }}</h3>
        <div class="salary-chart">
          <e-chart :build="chart" :name="t('salary.buffer_projection')" />
        </div>
      </q-card>

      <q-card flat class="k-surface salary-card">
        <h3 class="k-heading spa-text-heading">{{ t('salary.create_heading') }}</h3>
        <p v-if="proposal.create_refusal_key !== null" class="k-muted spa-text-body">
          {{ translated(proposal.create_refusal_key) }}
        </p>
        <template v-else>
          <div class="salary-fields">
            <q-input
              v-model="name"
              :label="t('salary.plan_name')"
              dense
              outlined
              maxlength="100"
              class="salary-field"
              v-bind="errorProps('name')"
            />
            <q-select
              v-model="from"
              :options="accountOptions"
              :label="t('salary.from_account')"
              emit-value
              map-options
              dense
              outlined
              class="salary-field"
              v-bind="errorProps('from_account_id')"
            />
            <q-select
              v-model="to"
              :options="accountOptions"
              :label="t('salary.to_account')"
              emit-value
              map-options
              dense
              outlined
              class="salary-field"
              v-bind="errorProps('to_account_id')"
            />
            <q-input
              v-model="start"
              type="date"
              :label="t('salary.start_date')"
              dense
              outlined
              stack-label
              class="salary-field salary-date"
              v-bind="errorProps('start_date')"
            />
          </div>
          <p class="k-muted spa-text-body">
            {{ t('salary.plan_amount', { salary: figuresText(proposal.salary) }) }}
          </p>
          <p v-if="errorProps('amount').error" class="k-trend--neg spa-text-body">
            {{ errorProps('amount').errorMessage }}
          </p>
          <div class="salary-create">
            <q-btn
              unelevated
              color="primary"
              icon="event_repeat"
              :label="t('salary.create_plan')"
              :loading="creating"
              :disable="created === request"
              @click="create"
            />
            <q-btn
              v-if="created !== null"
              flat
              no-caps
              color="primary"
              :label="t('salary.plan_open')"
              v-bind="linkTo('/planned')"
            />
          </div>
        </template>
      </q-card>
    </template>
  </div>
</template>

<style scoped>
.salary {
  display: flex;
  flex-direction: column;
  gap: 24px;
}
.salary-card {
  padding: 20px;
  border-radius: 12px;
}
.salary-card h3,
.salary-card p {
  margin: 0;
}
.salary-card p {
  margin-top: 12px;
}
.salary-window {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 16px;
}
.salary-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  gap: 8px;
}
.salary-kpis {
  display: flex;
  flex-wrap: wrap;
  gap: 32px;
  margin-top: 8px;
}
.salary-kpis > div {
  min-width: 9rem;
}
.salary-fields {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  gap: 16px;
  margin-top: 8px;
}
.salary-field {
  width: 14rem;
  max-width: 100%;
}
.salary-date {
  width: 12rem;
}
.salary-chart {
  height: 320px;
}
.salary-create {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
}
</style>

<style>
.spa-page:has(.salary) {
  max-width: 96rem;
}
</style>
