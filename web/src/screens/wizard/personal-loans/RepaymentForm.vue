<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Records a repayment of the loan it is given: linked to a transaction already in
 * the ledger, or mirrored as a new one on an account. The categories offered are of
 * the type the loan's repayment takes, which the API names and checks.
 */
import { Notify } from 'quasar';
import { computed, reactive, shallowRef } from 'vue';
import { api } from '../../../api/client';
import AmountField from '../../../components/AmountField.vue';
import CategoryPicker from '../../../components/CategoryPicker.vue';
import { useFieldErrors } from '../../../components/fieldErrors';
import FormDialog from '../../../components/FormDialog.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { candidateLabel, today } from './loansText';

type Schemas = components['schemas'];
type Loan = Schemas['PersonalLoanWithRepayments'];
type Candidate = Schemas['LoanLinkCandidate'];
type Option = { value: number; label: string };

const props = defineProps<{
  loan: Loan | null;
  accounts: readonly Schemas['AccountResponse'][];
  categories: readonly Schemas['CategoryOption'][];
}>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });

const FIELDS = [
  'amount',
  'date',
  'note',
  'link_transaction_id',
  'link_account_id',
  'link_category_id',
] as const;
const { clear, errorProps } = useFieldErrors(FIELDS, open);

const form = reactive({
  amount: '',
  date: '',
  note: '',
  transaction: null as number | null,
  account: null as number | null,
  category: null as number | null,
});

const alphabet = new Intl.Collator('pl');
const accountOptions = computed(() => [
  { value: null, label: t('personal_loans.repayment_field_link_none') },
  ...[...props.accounts]
    .sort((a, b) => alphabet.compare(a.name, b.name))
    .map((account) => ({ value: account.id, label: account.name })),
]);

const candidates = shallowRef<readonly Candidate[]>([]);
const options = computed<Option[]>(() =>
  candidates.value.map((candidate) => ({ value: candidate.id, label: candidateLabel(candidate) })),
);
const typed = shallowRef('');
const shown = computed(() => {
  const wanted = typed.value.toLocaleLowerCase();
  return options.value.filter((option) => option.label.toLocaleLowerCase().includes(wanted));
});
const picked = computed(() => options.value.find((o) => o.value === form.transaction) ?? null);

function filter(text: string, update: (apply: () => void) => void): void {
  update(() => {
    typed.value = text;
  });
}

async function loadCandidates(): Promise<void> {
  candidates.value = [];
  const { data } = await api.GET('/api/v1/personal-loans/link-candidates');
  if (data !== undefined) candidates.value = data;
}

function reset(): void {
  clear();
  typed.value = '';
  Object.assign(form, {
    amount: '',
    date: today(),
    note: '',
    transaction: null,
    account: null,
    category: null,
  });
  void loadCandidates();
}

async function save(): Promise<boolean> {
  const loan = props.loan;
  if (loan === null) return false;
  clear();
  const { response } = await api.POST('/api/v1/personal-loans/{loan_id}/repayments', {
    params: { path: { loan_id: loan.id } },
    body: {
      amount: form.amount,
      date: form.date,
      note: form.note,
      link_transaction_id: form.transaction,
      link_account_id: form.account,
      link_category_id: form.category,
    },
  });
  const errored = FIELDS.some((name) => errorProps(name).error);
  // 404 with no field: the loan went meanwhile, so there is nothing to repay.
  if (!response.ok && (response.status !== 404 || errored)) return false;
  if (response.ok) {
    Notify.create({ type: 'positive', message: t('personal_loans.repayment_recorded') });
  }
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="t('personal_loans.repayment_dialog_title')"
    :save="save"
    @reset="reset"
  >
    <div class="repayment-pair">
      <amount-field
        v-model="form.amount"
        class="spa-grow"
        :label="t('personal_loans.repayment_field_amount')"
        v-bind="errorProps('amount')"
      />
      <q-input
        v-model="form.date"
        class="spa-grow"
        type="date"
        stack-label
        :label="t('personal_loans.repayment_field_date')"
        v-bind="errorProps('date')"
      />
    </div>
    <q-input
      v-model="form.note"
      type="textarea"
      autogrow
      rows="2"
      maxlength="2000"
      :label="t('personal_loans.repayment_field_note')"
      v-bind="errorProps('note')"
    />
    <q-select
      :model-value="picked"
      :options="shown"
      use-input
      clearable
      input-debounce="0"
      :label="t('personal_loans.repayment_field_link_transaction')"
      v-bind="errorProps('link_transaction_id')"
      @filter="filter"
      @update:model-value="(option: Option | null) => (form.transaction = option?.value ?? null)"
    />
    <q-select
      v-model="form.account"
      :options="accountOptions"
      emit-value
      map-options
      :label="t('personal_loans.repayment_field_link_account')"
      :hint="t('personal_loans.repayment_field_link_hint')"
      v-bind="errorProps('link_account_id')"
    />
    <category-picker
      v-if="loan !== null"
      v-model="form.category"
      clearable
      :options="categories"
      :type="loan.repayment_category_type"
      :label="t('personal_loans.repayment_field_link_category')"
      v-bind="errorProps('link_category_id')"
    />
  </form-dialog>
</template>

<style scoped>
.repayment-pair {
  display: flex;
  gap: 12px;
  align-items: flex-start;
}
@media (max-width: 599px) {
  .repayment-pair {
    flex-direction: column;
    align-items: stretch;
  }
}
</style>
