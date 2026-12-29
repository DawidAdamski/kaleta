<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Credit Calculator: a loan the member describes, worked out by the API
 * (`POST /credit/simulation`) and nothing saved. The form on the left, and beside it
 * the figures, what a monthly overpayment saves, the balance over time and the
 * schedule. It opens with a sample loan worked out, as the NiceGUI page did.
 */
import { computed, defineAsyncComponent, reactive, ref, shallowRef } from 'vue';
import { api } from '../../api/client';
import AmountField from '../../components/AmountField.vue';
import type { ChartColours } from '../../components/charts';
import { useFieldErrors } from '../../components/fieldErrors';
import PageTitle from '../../components/PageTitle.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { moneyText } from '../../money';
import { useSessionStore } from '../../stores/session';
import { wholeNumber } from '../credit/creditText';
import { balanceChart } from './balanceChart';
import { earlierText, termText } from './calculatorText';
import ScheduleTable from './ScheduleTable.vue';

type Simulation = components['schemas']['LoanSimulation'];
type Kind = components['schemas']['InstallmentKind'];

const EChart = defineAsyncComponent(() => import('../../components/EChart.vue'));
const FIELDS = ['kind', 'principal', 'annual_rate', 'term_months', 'extra_payment'] as const;

const session = useSessionStore();
const currency = computed(() => session.session?.currency ?? '');

const form = reactive({
  kind: 'equal' as Kind,
  principal: '300000.00',
  rate: '7.50',
  term: '360',
  extra: '0.00',
});
const kinds = computed(() => [
  { value: 'equal', label: t('credit_calculator.equal_installments') },
  { value: 'decreasing', label: t('credit_calculator.decreasing_installments') },
]);

/** The form is always open: a refusal stands at its field. */
const { clear, errorProps } = useFieldErrors(FIELDS, ref(true));
const loan = shallowRef<Simulation | null>(null);
const refused = ref(false);
const busy = ref(false);
/** Only the answer to the latest click is shown, whichever arrives last. */
let asked = 0;

async function calculate(): Promise<void> {
  clear();
  const mine = ++asked;
  busy.value = true;
  const { data } = await api.POST('/api/v1/credit/simulation', {
    body: {
      kind: form.kind,
      principal: form.principal,
      annual_rate: form.rate,
      term_months: wholeNumber(form.term),
      extra_payment: form.extra,
    },
  });
  if (mine !== asked) return;
  busy.value = false;
  loan.value = data ?? null;
  refused.value = data === undefined;
}

const saved = computed(() => {
  const overpayment = loan.value?.overpayment;
  if (overpayment === null || overpayment === undefined) return null;
  return t('credit_calculator.save_interest', {
    amount: moneyText(overpayment.interest_saved, currency.value),
    time: earlierText(overpayment.time_saved, overpayment.months_saved),
  });
});

const chart = computed(() => {
  const answer = loan.value;
  return answer === null ? null : (colours: ChartColours) => balanceChart(answer, colours);
});

void calculate();
</script>

<template>
  <page-title :title="t('credit_calculator.title')" />
  <div class="calc-layout">
    <q-card flat class="k-surface calc-form">
      <h3 class="k-heading spa-text-subheading">{{ t('credit_calculator.loan_parameters') }}</h3>
      <!-- The API checks the fields; the browser's own check would stop the click silently. -->
      <form class="calc-fields" novalidate @submit.prevent="calculate">
        <q-select
          v-model="form.kind"
          :options="kinds"
          emit-value
          map-options
          :label="t('credit_calculator.payment_type')"
          v-bind="errorProps('kind')"
        />
        <amount-field
          v-model="form.principal"
          :label="t('credit_calculator.loan_amount', { currency })"
          v-bind="errorProps('principal')"
        />
        <amount-field
          v-model="form.rate"
          :label="t('credit_calculator.annual_rate')"
          v-bind="errorProps('annual_rate')"
        />
        <q-input
          v-model="form.term"
          type="number"
          min="1"
          max="600"
          step="1"
          inputmode="numeric"
          :label="t('credit_calculator.term_months')"
          v-bind="errorProps('term_months')"
        />
        <q-separator class="calc-separator" />
        <div class="spa-text-small spa-strong k-muted">
          {{ t('credit_calculator.overpayment') }}
        </div>
        <amount-field
          v-model="form.extra"
          :label="t('credit_calculator.extra_payment', { currency })"
          v-bind="errorProps('extra_payment')"
        />
        <q-btn
          type="submit"
          unelevated
          color="primary"
          icon="calculate"
          class="calc-submit"
          :loading="busy"
          :label="t('credit_calculator.calculate')"
        />
      </form>
    </q-card>

    <div class="calc-results">
      <div v-if="refused" class="spa-text-body k-muted calc-refused">
        {{ t('credit_calculator.valid_params') }}
      </div>
      <template v-else-if="loan !== null">
        <div class="calc-figures">
          <q-card flat class="k-surface calc-figure">
            <template v-if="loan.monthly_payment === null">
              <div class="spa-text-small k-muted calc-label">
                {{ t('credit_calculator.first_last_payment') }}
              </div>
              <div class="spa-text-subheading k-mono calc-value">
                {{ moneyText(loan.first_payment, currency) }} →
                {{ moneyText(loan.last_payment, currency) }}
              </div>
            </template>
            <template v-else>
              <div class="spa-text-small k-muted calc-label">
                {{ t('credit_calculator.monthly_payment') }}
              </div>
              <div class="spa-text-heading k-mono calc-value">
                {{ moneyText(loan.monthly_payment, currency) }}
              </div>
            </template>
          </q-card>
          <q-card flat class="k-surface calc-figure">
            <div class="spa-text-small k-muted calc-label">
              {{ t('credit_calculator.total_interest') }}
            </div>
            <div class="spa-text-heading k-mono text-negative calc-value">
              {{ moneyText(loan.total_interest, currency) }}
            </div>
          </q-card>
          <q-card flat class="k-surface calc-figure">
            <div class="spa-text-small k-muted calc-label">
              {{ t('credit_calculator.total_cost') }}
            </div>
            <div class="spa-text-heading k-mono calc-value">
              {{ moneyText(loan.total_cost, currency) }}
            </div>
          </q-card>
          <q-card flat class="k-surface calc-figure">
            <div class="spa-text-small k-muted calc-label">
              {{ t('credit_calculator.loan_term') }}
            </div>
            <div class="spa-text-heading calc-value">{{ termText(loan.term) }}</div>
          </q-card>
        </div>

        <q-card v-if="saved !== null" flat class="k-surface calc-saved">
          <q-icon name="savings" color="positive" size="24px" />
          <div>
            <div class="spa-text-body spa-strong text-positive">
              {{ t('credit_calculator.overpayment_savings') }}
            </div>
            <div class="spa-text-body k-muted">{{ saved }}</div>
          </div>
        </q-card>

        <q-card flat class="k-surface calc-section">
          <div class="calc-section-head">
            <q-icon name="show_chart" color="primary" size="20px" />
            <h3 class="k-heading spa-text-body spa-strong">
              {{ t('credit_calculator.remaining_balance') }}
            </h3>
          </div>
          <div class="calc-chart">
            <e-chart
              v-if="chart !== null"
              :build="chart"
              :name="t('credit_calculator.remaining_balance')"
            />
          </div>
        </q-card>

        <q-card flat class="k-surface calc-section">
          <div class="calc-section-head">
            <q-icon name="table_rows" color="primary" size="20px" />
            <h3 class="k-heading spa-text-body spa-strong">
              {{ t('credit_calculator.payment_schedule') }}
            </h3>
          </div>
          <schedule-table
            :months="loan.overpayment?.schedule ?? loan.schedule"
            :overpaid="loan.overpayment !== null"
            :currency="currency"
          />
        </q-card>
      </template>
    </div>
  </div>
</template>

<style scoped>
.calc-layout {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  gap: 24px;
  margin-top: 16px;
}
.calc-form {
  flex: none;
  width: 320px;
  max-width: 100%;
  padding: 24px;
  border-radius: 12px;
}
.calc-fields {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-top: 8px;
}
.calc-separator {
  margin: 12px 0;
}
.calc-submit {
  width: 100%;
  margin-top: 12px;
}
/* Beside the form when there is room for both, under it on a phone. */
.calc-results {
  display: flex;
  flex: 1 1 360px;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}
.calc-refused {
  margin-top: 16px;
}
.calc-figures {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
}
.calc-figure {
  flex: 1;
  min-width: 9rem;
  padding: 16px;
  border-radius: 12px;
}
.calc-label {
  text-transform: uppercase;
  letter-spacing: 0.05em;
}
.calc-value {
  margin-top: 4px;
  overflow-wrap: anywhere;
}
.calc-saved {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 16px;
  border: 2px solid var(--q-positive);
  border-radius: 12px;
}
.calc-section {
  border-radius: 12px;
  overflow: hidden;
}
.calc-section-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 16px 4px;
}
.calc-chart {
  height: 288px;
  padding: 0 8px 8px;
}
</style>
