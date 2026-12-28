<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * A payment out of the fund (KAL-IRR-004, -005): of one item, or of nothing planned.
 * Choosing an item offers its category; without one the API takes the item's own.
 */
import { Notify } from 'quasar';
import { computed, reactive } from 'vue';
import { api } from '../../../api/client';
import AmountField from '../../../components/AmountField.vue';
import CategoryPicker from '../../../components/CategoryPicker.vue';
import { useFieldErrors } from '../../../components/fieldErrors';
import FormDialog from '../../../components/FormDialog.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { UNPLANNED, paidForOptions } from './irregularText';

type Schemas = components['schemas'];

const props = defineProps<{
  fundId: number;
  items: readonly Schemas['IrregularItemResponse'][];
  categories: readonly Schemas['CategoryOption'][];
}>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });

const FIELDS = ['item_id', 'amount', 'date', 'description', 'category_id'] as const;
const { clear, errorProps } = useFieldErrors(FIELDS, open);
const form = reactive({
  item: UNPLANNED,
  amount: '',
  date: '',
  description: '',
  category: null as number | null,
});
const options = computed(() => paidForOptions(props.items));

/** Today in this browser, as `<input type="date">` writes a day. */
function today(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${now.getFullYear()}-${month}-${day}`;
}

function reset(): void {
  clear();
  Object.assign(form, {
    item: UNPLANNED,
    amount: '',
    date: today(),
    description: '',
    category: null,
  });
}

function pickItem(id: number): void {
  form.item = id;
  const category = props.items.find((item) => item.id === id)?.category_id;
  if (category !== null && category !== undefined) form.category = category;
}

async function save(): Promise<boolean> {
  clear();
  const { response } = await api.POST('/api/v1/reserve-funds/{fund_id}/payments', {
    params: { path: { fund_id: props.fundId } },
    body: {
      item_id: form.item === UNPLANNED ? null : form.item,
      amount: form.amount,
      date: form.date,
      description: form.description,
      category_id: form.category,
    },
  });
  if (!response.ok && response.status !== 404) return false;
  if (response.ok)
    Notify.create({ type: 'positive', message: t('irregular_fund.payment_recorded') });
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="t('irregular_fund.record_payment')"
    :save="save"
    :width="420"
    :action="{ label: t('irregular_fund.record') }"
    @reset="reset"
  >
    <q-select
      :model-value="form.item"
      :options="options"
      emit-value
      map-options
      :label="t('irregular_fund.paid_for')"
      v-bind="errorProps('item_id')"
      @update:model-value="pickItem"
    />
    <amount-field v-model="form.amount" :label="t('common.amount')" v-bind="errorProps('amount')" />
    <q-input
      v-model="form.date"
      type="date"
      stack-label
      :label="t('common.date')"
      v-bind="errorProps('date')"
    />
    <q-input
      v-model="form.description"
      :label="t('common.description')"
      v-bind="errorProps('description')"
    />
    <category-picker
      v-model="form.category"
      clearable
      type="expense"
      :options="categories"
      v-bind="errorProps('category_id')"
    />
  </form-dialog>
</template>
