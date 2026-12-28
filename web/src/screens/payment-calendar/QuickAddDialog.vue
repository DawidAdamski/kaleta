<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * A new plan that starts on the picked day: active, every one period, an expense paid
 * once from the first account unless changed. What may be saved is the API's to say.
 */
import { Notify } from 'quasar';
import { reactive } from 'vue';
import { api } from '../../api/client';
import AmountField from '../../components/AmountField.vue';
import CategoryPicker from '../../components/CategoryPicker.vue';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';

type Kind = components['schemas']['TransactionType'];
type Frequency = components['schemas']['RecurrenceFrequency'];

const props = defineProps<{
  date: string;
  accounts: readonly { readonly id: number; readonly name: string }[];
  categories: readonly components['schemas']['CategoryOption'][];
}>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });

const FIELDS = ['name', 'account_id', 'type', 'amount', 'category_id', 'frequency'] as const;
const form = reactive({
  name: '',
  account_id: null as number | null,
  type: 'expense' as Kind,
  amount: '',
  category_id: null as number | null,
  frequency: 'once' as Frequency,
});
const { clear, errorProps } = useFieldErrors(FIELDS, open);

const kinds: readonly { value: Kind; label: string }[] = [
  { value: 'expense', label: t('common.expense') },
  { value: 'income', label: t('common.income') },
  { value: 'transfer', label: t('common.transfer') },
];
const frequencies: readonly { value: Frequency; label: string }[] = [
  { value: 'once', label: t('planned.freq_once') },
  { value: 'weekly', label: t('planned.freq_weekly') },
  { value: 'monthly', label: t('planned.freq_monthly') },
  { value: 'yearly', label: t('planned.freq_yearly') },
];

function reset(): void {
  clear();
  Object.assign(form, {
    name: '',
    account_id: props.accounts[0]?.id ?? null,
    type: 'expense',
    amount: '',
    category_id: null,
    frequency: 'once',
  });
}

async function save(): Promise<boolean> {
  clear();
  const { response } = await api.POST('/api/v1/planned-transactions/', {
    body: {
      name: form.name,
      // A text the API cannot read as an amount is refused at its field.
      amount: form.amount,
      type: form.type,
      // Only a family without accounts has none to offer; the API refuses id 0.
      account_id: form.account_id ?? 0,
      category_id: form.category_id,
      frequency: form.frequency,
      interval: 1,
      start_date: props.date,
      is_active: true,
    },
  });
  if (!response.ok) return false;
  Notify.create({ type: 'positive', message: t('planned.created') });
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="t('payment_calendar.quick_add_title')"
    :width="460"
    :save="save"
    @reset="reset"
  >
    <q-input v-model="form.name" autofocus :label="t('planned.name')" v-bind="errorProps('name')" />
    <div class="quick-pair">
      <q-select
        v-model="form.account_id"
        class="spa-grow"
        :options="accounts"
        option-value="id"
        option-label="name"
        emit-value
        map-options
        :label="t('common.account')"
        v-bind="errorProps('account_id')"
      />
      <q-select
        v-model="form.type"
        class="spa-grow"
        :options="kinds"
        emit-value
        map-options
        :label="t('common.type')"
        v-bind="errorProps('type')"
      />
    </div>
    <div class="quick-pair">
      <amount-field
        v-model="form.amount"
        class="spa-grow"
        :label="t('common.amount')"
        v-bind="errorProps('amount')"
      />
      <category-picker
        v-model="form.category_id"
        class="spa-grow"
        clearable
        :options="categories"
        v-bind="errorProps('category_id')"
      />
    </div>
    <q-select
      v-model="form.frequency"
      :options="frequencies"
      emit-value
      map-options
      :label="t('planned.frequency')"
      v-bind="errorProps('frequency')"
    />
    <div class="k-muted spa-text-body">{{ t('payment_calendar.quick_add_for', { date }) }}</div>
  </form-dialog>
</template>

<style scoped>
.quick-pair {
  display: flex;
  gap: 12px;
}
.quick-pair > * {
  min-width: 0;
}
</style>
