<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Adds a plan, or edits the one it is given. What may be saved is the API's to say;
 * its refusals stand at their field.
 */
import { Notify } from 'quasar';
import { computed, reactive, watch } from 'vue';
import { api } from '../../api/client';
import AmountField from '../../components/AmountField.vue';
import CategoryPicker from '../../components/CategoryPicker.vue';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { sameAmount } from '../../money';
import PayeeField, { type Payee } from '../transactions/PayeeField.vue';
import { FREQUENCIES } from './plannedText';

type Schemas = components['schemas'];
type Plan = Schemas['PlannedTransactionListItem'];
type Kind = Schemas['TransactionType'];
type Frequency = Schemas['RecurrenceFrequency'];

const props = defineProps<{
  plan: Plan | null;
  accounts: readonly Schemas['AccountResponse'][];
  categories: readonly Schemas['CategoryOption'][];
  payees: readonly Payee[];
}>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });

const FIELDS = [
  'name',
  'account_id',
  'type',
  'amount',
  'category_id',
  'target_account_id',
  'payee_id',
  'payee_name',
  'description',
  'frequency',
  'interval',
  'start_date',
  'end_date',
  'is_active',
] as const;
const { clear, errorProps } = useFieldErrors(FIELDS, open);

const form = reactive({
  name: '',
  account: null as number | null,
  type: 'expense' as Kind,
  amount: '',
  category: null as number | null,
  target: null as number | null,
  payee: null as Payee | null,
  description: '',
  frequency: 'monthly' as Frequency,
  interval: '1',
  start: '',
  end: '',
  active: true,
});

const alphabet = new Intl.Collator('pl');
const accountOptions = computed(() =>
  [...props.accounts]
    .sort((a, b) => alphabet.compare(a.name, b.name))
    .map((account) => ({ value: account.id, label: account.name })),
);
const kindOptions = computed(() =>
  (['income', 'expense', 'transfer'] as const).map((kind) => ({
    value: kind,
    label: t(`common.${kind}`),
  })),
);
const frequencyOptions = computed(() =>
  FREQUENCIES.map((frequency) => ({ value: frequency, label: t(`planned.freq_${frequency}`) })),
);
const transfer = computed(() => form.type === 'transfer');
const categoryType = computed(() => (form.type === 'income' ? 'income' : 'expense'));

/** Today in this browser, as `<input type="date">` writes a day. */
function today(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${now.getFullYear()}-${month}-${day}`;
}

function payeeOf(plan: Plan): Payee | null {
  if (plan.payee_id === null || plan.payee_id === undefined) return null;
  return { id: plan.payee_id, name: plan.payee_name ?? '' };
}

function blank(): typeof form {
  return {
    name: '',
    account: accountOptions.value[0]?.value ?? null,
    type: 'expense',
    amount: '',
    category: null,
    target: null,
    payee: null,
    description: '',
    frequency: 'monthly',
    interval: '1',
    start: today(),
    end: '',
    active: true,
  };
}

function filled(plan: Plan): typeof form {
  return {
    name: plan.name,
    account: plan.account_id,
    type: plan.type,
    amount: String(plan.amount),
    category: plan.category_id,
    target: plan.target_account_id ?? null,
    payee: payeeOf(plan),
    description: plan.description ?? '',
    frequency: plan.frequency,
    interval: String(plan.interval),
    start: plan.start_date,
    end: plan.end_date ?? '',
    active: plan.is_active,
  };
}

function reset(): void {
  clear();
  Object.assign(form, props.plan === null ? blank() : filled(props.plan));
}

/** A form opened before the accounts arrived starts on the first of them once they do. */
watch(accountOptions, (options) => {
  if (open.value && props.plan === null && form.account === null) {
    form.account = options[0]?.value ?? null;
  }
});

/** A category is of the plan's type, and a transfer has none. */
function changeType(kind: Kind): void {
  form.type = kind;
  form.category = null;
}

function payeeBody(): { payee_id: number | null; payee_name: string | null } {
  const payee = form.payee;
  if (payee === null) return { payee_id: null, payee_name: null };
  return payee.id === null
    ? { payee_id: null, payee_name: payee.name }
    : { payee_id: payee.id, payee_name: null };
}

/** What is no whole number is the API's to refuse, at the field; nothing is one step. */
function interval(): number {
  const text = String(form.interval);
  return text === '' ? 1 : Number(text);
}

function body() {
  return {
    name: form.name,
    account_id: form.account ?? 0,
    type: form.type,
    category_id: transfer.value ? null : form.category,
    target_account_id: transfer.value ? form.target : null,
    ...payeeBody(),
    description: form.description,
    frequency: form.frequency,
    interval: interval(),
    start_date: form.start,
    end_date: form.end || null,
    is_active: form.active,
  };
}

function send() {
  const plan = props.plan;
  if (plan === null) {
    return api.POST('/api/v1/planned-transactions/', { body: { ...body(), amount: form.amount } });
  }
  // An amount the member did not touch is not sent: a price change may have moved it.
  const amount = sameAmount(form.amount, String(plan.amount)) ? {} : { amount: form.amount };
  return api.PUT('/api/v1/planned-transactions/{pt_id}', {
    params: { path: { pt_id: plan.id } },
    body: { ...body(), ...amount },
  });
}

const errored = computed(() => FIELDS.some((name) => errorProps(name).error));

async function save(): Promise<boolean> {
  clear();
  const message = props.plan === null ? t('planned.created') : t('planned.updated');
  const { response } = await send();
  // 404: the plan went meanwhile, so there is nothing left to edit. When a field
  // claimed it, what the plan names is gone, and the form stays.
  if (!response.ok && (response.status !== 404 || errored.value)) return false;
  if (response.ok) Notify.create({ type: 'positive', message });
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="plan === null ? t('planned.add') : t('planned.edit')"
    :save="save"
    :width="540"
    @reset="reset"
  >
    <q-input v-model="form.name" :label="t('planned.name')" v-bind="errorProps('name')" />
    <div class="planned-pair">
      <q-select
        v-model="form.account"
        class="spa-grow"
        :options="accountOptions"
        emit-value
        map-options
        :label="t('common.account')"
        v-bind="errorProps('account_id')"
      />
      <q-select
        :model-value="form.type"
        class="spa-grow"
        :options="kindOptions"
        emit-value
        map-options
        :label="t('common.type')"
        v-bind="errorProps('type')"
        @update:model-value="changeType"
      />
    </div>
    <div class="planned-pair">
      <amount-field
        v-model="form.amount"
        class="spa-grow"
        :label="t('common.amount')"
        v-bind="errorProps('amount')"
      />
      <category-picker
        v-if="!transfer"
        v-model="form.category"
        class="spa-grow"
        clearable
        :options="categories"
        :type="categoryType"
        v-bind="errorProps('category_id')"
      />
      <div v-else class="spa-grow" />
    </div>
    <q-select
      v-if="transfer"
      v-model="form.target"
      :options="accountOptions"
      emit-value
      map-options
      clearable
      :label="t('transactions.to_account')"
      v-bind="errorProps('target_account_id')"
    />
    <payee-field
      v-model="form.payee"
      :payees="payees"
      v-bind="errorProps('payee_name').error ? errorProps('payee_name') : errorProps('payee_id')"
    />
    <q-input
      v-model="form.description"
      type="textarea"
      autogrow
      rows="2"
      :label="t('common.description')"
      v-bind="errorProps('description')"
    />
    <q-separator />
    <div class="spa-text-body spa-strong k-muted">{{ t('planned.recurrence') }}</div>
    <div class="planned-pair">
      <q-select
        v-model="form.frequency"
        class="spa-grow"
        :options="frequencyOptions"
        emit-value
        map-options
        :label="t('planned.frequency')"
        v-bind="errorProps('frequency')"
      />
      <q-input
        v-if="form.frequency !== 'once'"
        v-model="form.interval"
        class="spa-grow"
        type="number"
        min="1"
        step="1"
        inputmode="numeric"
        :label="t('planned.interval')"
        v-bind="errorProps('interval')"
      />
      <div v-else class="spa-grow" />
    </div>
    <div class="planned-pair">
      <q-input
        v-model="form.start"
        class="spa-grow"
        type="date"
        stack-label
        :label="t('planned.start_date')"
        v-bind="errorProps('start_date')"
      />
      <q-input
        v-model="form.end"
        class="spa-grow"
        type="date"
        stack-label
        clearable
        :label="t('planned.end_date')"
        v-bind="errorProps('end_date')"
        @clear="form.end = ''"
      />
    </div>
    <q-toggle v-model="form.active" :label="t('planned.active')" />
  </form-dialog>
</template>

<style scoped>
.planned-pair {
  display: flex;
  gap: 12px;
  align-items: flex-start;
}
@media (max-width: 599px) {
  .planned-pair {
    flex-direction: column;
    align-items: stretch;
  }
}
</style>
