<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Adds a loan, or edits the one it is given. The person is sent by name: the API
 * finds them or adds them with the loan, in one transaction. Its refusals stand at
 * their field.
 */
import { Notify } from 'quasar';
import { computed, reactive, shallowRef } from 'vue';
import { api } from '../../../api/client';
import AmountField from '../../../components/AmountField.vue';
import { useFieldErrors } from '../../../components/fieldErrors';
import FormDialog from '../../../components/FormDialog.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { sameAmount } from '../../../money';
import { candidateLabel, today } from './loansText';

type Loan = components['schemas']['PersonalLoanWithRepayments'];
type Candidate = components['schemas']['LoanLinkCandidate'];
type Direction = Loan['direction'];
type Option = { value: number; label: string };

const props = defineProps<{ loan: Loan | null }>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });

const FIELDS = [
  'counterparty_name',
  'direction',
  'principal',
  'currency',
  'opened_at',
  'due_at',
  'notes',
  'transaction_id',
] as const;
const { clear, errorProps } = useFieldErrors(FIELDS, open);

const form = reactive({
  name: '',
  direction: 'outgoing' as Direction,
  principal: '',
  currency: 'PLN',
  opened: '',
  due: '',
  transaction: null as number | null,
  notes: '',
});

const directionOptions = computed(() => [
  { value: 'outgoing', label: t('personal_loans.direction_outgoing') },
  { value: 'incoming', label: t('personal_loans.direction_incoming') },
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

/** Recent transactions nobody links yet, and the one this loan links, however old. */
async function loadCandidates(loan: Loan | null): Promise<void> {
  candidates.value = [];
  const own = loan?.transaction_id;
  const { data } = await api.GET('/api/v1/personal-loans/link-candidates', {
    params: { query: own ? { include_ids: [own] } : {} },
  });
  if (data !== undefined) candidates.value = data;
}

function reset(): void {
  clear();
  typed.value = '';
  const loan = props.loan;
  Object.assign(
    form,
    loan === null
      ? {
          name: '',
          direction: 'outgoing',
          principal: '',
          currency: 'PLN',
          opened: today(),
          due: '',
          transaction: null,
          notes: '',
        }
      : {
          name: loan.counterparty_name,
          direction: loan.direction,
          principal: loan.principal,
          currency: loan.currency,
          opened: loan.opened_at,
          due: loan.due_at ?? '',
          transaction: loan.transaction_id ?? null,
          notes: loan.notes ?? '',
        },
  );
  void loadCandidates(loan);
}

/** Picking yesterday's transfer on a fresh loan fills its amount; a typed one stays. */
function pick(option: Option | null): void {
  const id = option?.value ?? null;
  form.transaction = id;
  const amount = candidates.value.find((candidate) => candidate.id === id)?.amount;
  if (amount !== undefined && (form.principal === '' || sameAmount(form.principal, '0'))) {
    form.principal = amount;
  }
}

function body() {
  return {
    counterparty_name: form.name,
    direction: form.direction,
    currency: form.currency,
    opened_at: form.opened,
    due_at: form.due || null,
    notes: form.notes,
    transaction_id: form.transaction,
  };
}

function send() {
  const loan = props.loan;
  if (loan === null) {
    return api.POST('/api/v1/personal-loans/', {
      body: { ...body(), principal: form.principal },
    });
  }
  // An amount the member did not touch is not sent back.
  const principal = sameAmount(form.principal, loan.principal) ? {} : { principal: form.principal };
  return api.PUT('/api/v1/personal-loans/{loan_id}', {
    params: { path: { loan_id: loan.id } },
    body: { ...body(), ...principal },
  });
}

const errored = computed(() => FIELDS.some((name) => errorProps(name).error));

async function save(): Promise<boolean> {
  clear();
  const { response } = await send();
  // 404: the loan went meanwhile. When a field claimed it, what it names is gone.
  if (!response.ok && (response.status !== 404 || errored.value)) return false;
  if (response.ok) Notify.create({ type: 'positive', message: t('personal_loans.saved') });
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="
      loan === null ? t('personal_loans.dialog_title_new') : t('personal_loans.dialog_title_edit')
    "
    :save="save"
    @reset="reset"
  >
    <q-input
      v-model="form.name"
      :label="t('personal_loans.field_counterparty')"
      :hint="t('personal_loans.field_counterparty_hint')"
      maxlength="200"
      v-bind="errorProps('counterparty_name')"
    />
    <q-select
      v-model="form.direction"
      :options="directionOptions"
      emit-value
      map-options
      :label="t('personal_loans.field_direction')"
      v-bind="errorProps('direction')"
    />
    <div class="loan-pair">
      <amount-field
        v-model="form.principal"
        class="spa-grow"
        :label="t('personal_loans.field_principal')"
        v-bind="errorProps('principal')"
      />
      <q-input
        v-model="form.currency"
        class="loan-currency"
        maxlength="3"
        :label="t('personal_loans.field_currency')"
        v-bind="errorProps('currency')"
      />
    </div>
    <div class="loan-pair">
      <q-input
        v-model="form.opened"
        class="spa-grow"
        type="date"
        stack-label
        :label="t('personal_loans.field_opened_at')"
        v-bind="errorProps('opened_at')"
      />
      <q-input
        v-model="form.due"
        class="spa-grow"
        type="date"
        stack-label
        clearable
        :label="t('personal_loans.field_due_at')"
        v-bind="errorProps('due_at')"
        @clear="form.due = ''"
      />
    </div>
    <q-select
      :model-value="picked"
      :options="shown"
      use-input
      clearable
      input-debounce="0"
      :label="t('personal_loans.field_transaction')"
      :hint="t('personal_loans.field_transaction_hint')"
      v-bind="errorProps('transaction_id')"
      @filter="filter"
      @update:model-value="pick"
    />
    <q-input
      v-model="form.notes"
      type="textarea"
      autogrow
      rows="2"
      maxlength="4000"
      :label="t('personal_loans.field_notes')"
      v-bind="errorProps('notes')"
    />
  </form-dialog>
</template>

<style scoped>
.loan-pair {
  display: flex;
  gap: 12px;
  align-items: flex-start;
}
.loan-currency {
  width: 6rem;
}
@media (max-width: 599px) {
  .loan-pair {
    flex-direction: column;
    align-items: stretch;
  }
  .loan-currency {
    width: auto;
  }
}
</style>
