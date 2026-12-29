<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * One loan: its payment, what is left by its schedule, and how far it is. The
 * schedule is read when it is opened, its first rows only, as the old page showed it.
 */
import { ref, shallowRef } from 'vue';
import { api } from '../../api/client';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { figuresText } from '../../money';
import { barValue, dateText, STATUS_COLOR } from './creditText';

type Loan = components['schemas']['LoanView'];
type Schedule = components['schemas']['LoanSchedule'];

/** How many months the page shows of a schedule. */
const PREVIEW_ROWS = 6;

const props = defineProps<{ loan: Loan }>();
const schedule = shallowRef<Schedule | null>(null);
const failed = ref(false);
let asking = false;

async function loadSchedule(): Promise<void> {
  if (schedule.value !== null || asking) return;
  asking = true;
  failed.value = false;
  const { data } = await api.GET('/api/v1/credit/loans/{loan_id}/schedule', {
    params: { path: { loan_id: props.loan.id }, query: { limit: PREVIEW_ROWS } },
  });
  asking = false;
  if (data !== undefined) schedule.value = data;
  failed.value = data === undefined;
}

function money(amount: string): { amount: string; currency: string } {
  return { amount: figuresText(amount), currency: props.loan.currency };
}
</script>

<template>
  <q-card class="k-surface credit-item" :data-loan-id="loan.id">
    <div class="credit-head">
      <div class="credit-who">
        <q-icon name="account_balance" size="1.6rem" class="text-primary" />
        <div class="credit-name">
          <div class="spa-text-heading k-ink credit-wrap">{{ loan.account_name }}</div>
          <div class="spa-text-body k-muted">
            {{
              t('credit.loan_subtitle', {
                principal: figuresText(loan.principal),
                apr: figuresText(loan.apr),
                term: loan.term_months,
                currency: loan.currency,
              })
            }}
          </div>
        </div>
      </div>
      <div class="credit-figure">
        <div class="spa-text-subheading spa-strong">
          {{ t('credit.loan_monthly_payment', money(loan.monthly_payment)) }}
        </div>
        <div class="spa-text-small k-muted">
          {{ t('credit.loan_remaining', money(loan.remaining_balance)) }}
        </div>
      </div>
    </div>
    <q-linear-progress
      class="credit-bar"
      size="8px"
      color="primary"
      :value="barValue(loan.progress)"
    />
    <div class="credit-foot">
      <div>
        <div class="spa-text-small k-muted credit-label">{{ t('credit.next_due_label') }}</div>
        <div class="spa-text-body spa-strong">{{ dateText(loan.next_due_at) }}</div>
      </div>
      <div class="credit-end">
        <div class="spa-text-small k-muted credit-label">{{ t('credit.loan_progress_label') }}</div>
        <div class="spa-text-body spa-strong">
          {{ t('credit.loan_progress', { elapsed: loan.months_elapsed, total: loan.term_months }) }}
        </div>
      </div>
      <q-chip
        dense
        outline
        :color="STATUS_COLOR[loan.status]"
        :label="t(`credit.status_${loan.status}`)"
      />
    </div>
    <q-expansion-item
      dense
      class="credit-schedule"
      icon="list_alt"
      :label="t('credit.loan_schedule')"
      @before-show="loadSchedule"
    >
      <div v-if="failed" class="credit-more spa-text-small" role="alert">
        {{ t('common.load_failed') }}
        <q-btn flat dense color="primary" :label="t('common.try_again')" @click="loadSchedule" />
      </div>
      <q-spinner v-else-if="schedule === null" class="credit-spinner" />
      <div v-else class="credit-sched">
        <div class="credit-row credit-row--head spa-text-small k-muted">
          <span class="credit-month">{{ t('credit.sched_month') }}</span>
          <span class="credit-date">{{ t('credit.sched_date') }}</span>
          <span class="credit-num">{{ t('credit.sched_payment') }}</span>
          <span class="credit-num">{{ t('credit.sched_principal') }}</span>
          <span class="credit-num">{{ t('credit.sched_interest') }}</span>
          <span class="credit-num">{{ t('credit.sched_remaining') }}</span>
        </div>
        <div v-for="row in schedule.rows" :key="row.month" class="credit-row spa-text-body">
          <span class="credit-month k-muted">{{ row.month }}</span>
          <span class="credit-date">{{ dateText(row.date) }}</span>
          <span class="credit-num">{{ figuresText(row.payment) }} {{ loan.currency }}</span>
          <span class="credit-num">{{ figuresText(row.principal_paid) }}</span>
          <span class="credit-num k-muted">{{ figuresText(row.interest_paid) }}</span>
          <span class="credit-num">{{ figuresText(row.remaining_principal) }}</span>
        </div>
        <div
          v-if="schedule.total > schedule.rows.length"
          class="spa-text-small k-muted credit-more"
        >
          {{ t('credit.sched_and_more', { count: schedule.total - schedule.rows.length }) }}
        </div>
      </div>
    </q-expansion-item>
  </q-card>
</template>

<style scoped src="./credit.css"></style>
