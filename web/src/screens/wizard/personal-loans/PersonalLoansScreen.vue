<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Money lent to and borrowed from people: what is still owed, per currency, the
 * outstanding and the settled loans, and their repayments. `?focus=<id>` (a link of
 * the wizard's actions) scrolls to that loan and marks it.
 */
import { Notify } from 'quasar';
import { computed, nextTick, ref, shallowRef, watch } from 'vue';
import { useRoute } from 'vue-router';
import { api } from '../../../api/client';
import { useAnswer, useList } from '../../../api/list';
import ConfirmDialog from '../../../components/ConfirmDialog.vue';
import LoadFailed from '../../../components/LoadFailed.vue';
import PageTitle from '../../../components/PageTitle.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';
import LoanCard from './LoanCard.vue';
import LoanForm from './LoanForm.vue';
import { dateText } from './loansText';
import RepaymentForm from './RepaymentForm.vue';

type Loan = components['schemas']['PersonalLoanWithRepayments'];
type Repayment = components['schemas']['RepaymentResponse'];

const { items: loans, failed, reload } = useList(() => api.GET('/api/v1/personal-loans/'));
const totals = useAnswer(() => api.GET('/api/v1/personal-loans/totals'));
const accounts = useList(() => api.GET('/api/v1/accounts/'));
const categories = useList(() => api.GET('/api/v1/categories/options'));

/** The header stands over the list, so neither is shown until both are known. */
const ready = computed(() => totals.value.value !== null || totals.failed.value);
const outstanding = computed(() => (loans.value ?? []).filter((l) => l.status === 'outstanding'));
const settled = computed(() => (loans.value ?? []).filter((l) => l.status === 'settled'));

/** One line per currency; with no open loan, the two sums of nothing. */
const sums = computed(() => {
  const answer = totals.value.value;
  if (answer === null) return [];
  const perCurrency = answer.by_currency ?? [];
  return perCurrency.length > 0
    ? perCurrency
    : [{ currency: '', they_owe_you: answer.they_owe_you, you_owe: answer.you_owe }];
});

function sumText(amount: string, currency: string): string {
  return currency === '' ? figuresText(amount) : `${figuresText(amount)} ${currency}`;
}

async function reloadAll(): Promise<void> {
  await Promise.all([reload(), totals.reload()]);
}

const subject = shallowRef<Loan | null>(null);
const repayment = shallowRef<Repayment | null>(null);
const formOpen = ref(false);
const repayOpen = ref(false);
const deleteOpen = ref(false);
const deleteRepaymentOpen = ref(false);

function openForm(loan: Loan | null): void {
  subject.value = loan;
  formOpen.value = true;
}

function openRepayment(loan: Loan): void {
  subject.value = loan;
  repayOpen.value = true;
}

function askToDelete(loan: Loan): void {
  subject.value = loan;
  deleteOpen.value = true;
}

function askToDeleteRepayment(loan: Loan, paid: Repayment): void {
  subject.value = loan;
  repayment.value = paid;
  deleteRepaymentOpen.value = true;
}

async function remove(): Promise<void> {
  const loan = subject.value;
  if (loan === null) return;
  const { response } = await api.DELETE('/api/v1/personal-loans/{loan_id}', {
    params: { path: { loan_id: loan.id } },
  });
  if (response.ok) Notify.create({ type: 'positive', message: t('personal_loans.deleted') });
  await reloadAll();
}

async function removeRepayment(): Promise<void> {
  const loan = subject.value;
  const paid = repayment.value;
  if (loan === null || paid === null) return;
  const { response } = await api.DELETE(
    '/api/v1/personal-loans/{loan_id}/repayments/{repayment_id}',
    {
      params: { path: { loan_id: loan.id, repayment_id: paid.id } },
    },
  );
  if (response.ok) {
    Notify.create({ type: 'positive', message: t('personal_loans.repayment_deleted') });
  }
  await reloadAll();
}

const repaymentQuestion = computed(() => {
  const loan = subject.value;
  const paid = repayment.value;
  if (loan === null || paid === null) return '';
  return t('personal_loans.repayment_delete_confirm', {
    amount: figuresText(paid.amount),
    currency: loan.currency,
    date: dateText(paid.date),
  });
});

/** The loan a link asked for: scrolled to and marked once the list is there. */
const route = useRoute();
const focused = ref<number | null>(null);
watch(
  loans,
  async (list) => {
    const wanted = Number(route.query.focus);
    if (list === null || focused.value !== null || !Number.isInteger(wanted)) return;
    if (!list.some((loan) => loan.id === wanted)) return;
    focused.value = wanted;
    await nextTick();
    document
      .querySelector(`[data-loan-id="${wanted}"]`)
      ?.scrollIntoView({ block: 'center', behavior: 'smooth' });
  },
  { immediate: true },
);
</script>

<template>
  <div class="loans-screen">
    <page-title :title="t('personal_loans.title')" :subtitle="t('personal_loans.subtitle')">
      <div v-if="ready && totals.value.value !== null" class="loans-totals">
        <div class="loans-total">
          <div class="spa-text-small k-muted loans-total-label">
            {{ t('personal_loans.they_owe_you') }}
          </div>
          <div
            v-for="sum in sums"
            :key="`in-${sum.currency}`"
            class="spa-text-heading k-mono k-amount--in"
          >
            {{ sumText(sum.they_owe_you, sum.currency) }}
          </div>
        </div>
        <div class="loans-total">
          <div class="spa-text-small k-muted loans-total-label">
            {{ t('personal_loans.you_owe') }}
          </div>
          <div
            v-for="sum in sums"
            :key="`out-${sum.currency}`"
            class="spa-text-heading k-mono k-amount--out"
          >
            {{ sumText(sum.you_owe, sum.currency) }}
          </div>
        </div>
      </div>
    </page-title>
    <div class="loans-add">
      <q-btn color="primary" icon="add" :label="t('personal_loans.add')" @click="openForm(null)" />
    </div>

    <load-failed v-if="loans === null && failed" @retry="reloadAll" />
    <template v-else-if="loans !== null && ready">
      <q-card v-if="loans.length === 0" class="k-surface loans-card">
        <div class="spa-text-body k-muted">{{ t('personal_loans.empty') }}</div>
      </q-card>
      <q-card v-if="outstanding.length > 0" class="k-surface loans-card">
        <div class="loans-section-head">
          <h3 class="spa-text-heading k-heading">
            {{ t('personal_loans.section_outstanding') }}
          </h3>
          <q-badge
            rounded
            color="amber-7"
            :label="
              t('personal_loans.outstanding_count', {
                count: totals.value.value?.outstanding_count ?? outstanding.length,
              })
            "
          />
        </div>
        <loan-card
          v-for="loan in outstanding"
          :key="loan.id"
          :loan="loan"
          :focused="focused === loan.id"
          @edit="openForm(loan)"
          @repay="openRepayment(loan)"
          @delete="askToDelete(loan)"
          @delete-repayment="(paid) => askToDeleteRepayment(loan, paid)"
        />
      </q-card>
      <q-card v-if="settled.length > 0" class="k-surface loans-card">
        <div class="loans-section-head">
          <h3 class="spa-text-heading k-heading">{{ t('personal_loans.section_settled') }}</h3>
          <q-badge
            rounded
            color="positive"
            :label="
              t('personal_loans.settled_count', {
                count: totals.value.value?.settled_count ?? settled.length,
              })
            "
          />
        </div>
        <loan-card
          v-for="loan in settled"
          :key="loan.id"
          :loan="loan"
          :focused="focused === loan.id"
          @edit="openForm(loan)"
          @delete="askToDelete(loan)"
          @delete-repayment="(paid) => askToDeleteRepayment(loan, paid)"
        />
      </q-card>
    </template>

    <loan-form v-model="formOpen" :loan="subject" @changed="reloadAll" />
    <repayment-form
      v-model="repayOpen"
      :loan="subject"
      :accounts="accounts.items.value ?? []"
      :categories="categories.items.value ?? []"
      @changed="reloadAll"
    />
    <confirm-dialog
      v-model="deleteOpen"
      :title="t('personal_loans.confirm_delete_title')"
      :question="t('personal_loans.confirm_delete_body')"
      :action="{ label: t('personal_loans.confirm_delete_confirm'), icon: 'delete' }"
      @confirm="remove"
    />
    <confirm-dialog
      v-model="deleteRepaymentOpen"
      :title="t('personal_loans.repayment_delete_title')"
      :question="repaymentQuestion"
      :action="{ label: t('personal_loans.repayment_delete'), icon: 'delete' }"
      @confirm="removeRepayment"
    />
  </div>
</template>

<style scoped>
.loans-screen {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.loans-totals {
  display: flex;
  gap: 16px;
}
.loans-total {
  text-align: right;
}
.loans-total-label {
  text-transform: uppercase;
  letter-spacing: 0.05em;
}
.loans-add {
  display: flex;
  justify-content: flex-end;
}
.loans-card {
  padding: 20px;
}
.loans-section-head {
  display: flex;
  align-items: center;
  gap: 8px;
}
.loans-section-head h3 {
  margin: 0;
}
</style>

<style>
/* The wide page of the old one (`page_layout(wide=True)`). */
.spa-page:has(.loans-screen) {
  max-width: 96rem;
}
</style>
