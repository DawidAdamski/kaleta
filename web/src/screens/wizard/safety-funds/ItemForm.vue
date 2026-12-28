<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * A yearly cost of the fund: a new one, one to edit, or a suggestion to accept. For a
 * suggestion only what the member changed is sent; the rest comes from its live source.
 * The monthly figure under the amount is the API's (`/monthly-contribution`).
 */
import { Notify } from 'quasar';
import { computed, reactive, ref, watch } from 'vue';
import { api } from '../../../api/client';
import { onRefusal } from '../../../api/session';
import AmountField from '../../../components/AmountField.vue';
import CategoryPicker from '../../../components/CategoryPicker.vue';
import { useFieldErrors } from '../../../components/fieldErrors';
import FormDialog from '../../../components/FormDialog.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText, sameAmount } from '../../../money';
import { monthOptions } from './irregularText';

type Schemas = components['schemas'];
type Item = Schemas['IrregularItemResponse'];
type Suggestion = Schemas['IrregularSuggestion'];

const props = defineProps<{
  fundId: number;
  item: Item | null;
  suggestion: Suggestion | null;
  categories: readonly Schemas['CategoryOption'][];
}>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });

const FIELDS = ['name', 'yearly_amount', 'due_month', 'category_id'] as const;
const { clear, errorProps } = useFieldErrors(FIELDS, open);
const form = reactive({
  name: '',
  yearly: '',
  month: null as number | null,
  category: null as number | null,
});
const months = computed(monthOptions);
const preview = ref('');

function reset(): void {
  clear();
  const source = props.item ?? props.suggestion;
  form.name = source?.name ?? '';
  form.yearly = source?.yearly_amount ?? '';
  form.month = source?.due_month ?? null;
  form.category = source?.category_id ?? null;
}

/** The newest answer only: an older one arriving late would show the wrong figure. */
let asked = 0;
let timer: ReturnType<typeof setTimeout> | undefined;
watch(
  () => [form.yearly, open.value] as const,
  ([yearly, shown]) => {
    clearTimeout(timer);
    asked += 1;
    const mine = asked;
    if (!shown || yearly.trim() === '') {
      preview.value = '';
      return;
    }
    timer = setTimeout(async () => {
      // What is no amount above zero has no monthly figure, and no message either.
      const { data } = await api.GET('/api/v1/reserve-funds/monthly-contribution', {
        params: { query: { yearly_amount: yearly } },
        middleware: [onRefusal('validation_error', () => undefined)],
      });
      if (mine !== asked) return;
      preview.value = data
        ? t('irregular_fund.preview', { monthly: figuresText(data.monthly_contribution) })
        : '';
    }, 150);
  },
);

function overrides(suggestion: Suggestion) {
  return {
    ...(form.name !== suggestion.name ? { name: form.name } : {}),
    ...(sameAmount(form.yearly, suggestion.yearly_amount) ? {} : { yearly_amount: form.yearly }),
    ...(form.month !== (suggestion.due_month ?? null) ? { due_month: form.month } : {}),
    ...(form.category !== (suggestion.category_id ?? null) ? { category_id: form.category } : {}),
  };
}

function send() {
  const path = { params: { path: { fund_id: props.fundId } } };
  const fields = {
    name: form.name,
    yearly_amount: form.yearly,
    due_month: form.month,
    category_id: form.category,
  };
  if (props.suggestion !== null) {
    const suggestion = props.suggestion;
    return api.POST('/api/v1/reserve-funds/{fund_id}/suggestions/accept', {
      ...path,
      body: {
        source_kind: suggestion.source_kind,
        source_id: suggestion.source_id,
        overrides: overrides(suggestion),
      },
    });
  }
  if (props.item === null) {
    return api.POST('/api/v1/reserve-funds/{fund_id}/items', { ...path, body: fields });
  }
  return api.PUT('/api/v1/reserve-funds/{fund_id}/items/{item_id}', {
    params: { path: { fund_id: props.fundId, item_id: props.item.id } },
    body: fields,
  });
}

const errored = computed(() => FIELDS.some((name) => errorProps(name).error));

async function save(): Promise<boolean> {
  clear();
  const { response } = await send();
  if (!response.ok && (response.status !== 404 || errored.value)) return false;
  if (response.ok) Notify.create({ type: 'positive', message: t('irregular_fund.item_saved') });
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="item === null ? t('irregular_fund.add_item') : t('irregular_fund.edit_item')"
    :save="save"
    :width="420"
    @reset="reset"
  >
    <q-input
      v-model="form.name"
      :label="t('irregular_fund.item_name')"
      v-bind="errorProps('name')"
    />
    <div>
      <amount-field
        v-model="form.yearly"
        :label="t('irregular_fund.yearly_amount')"
        v-bind="errorProps('yearly_amount')"
      />
      <div class="spa-text-body k-muted" data-testid="irregular-item-preview">{{ preview }}</div>
    </div>
    <q-select
      v-model="form.month"
      :options="months"
      emit-value
      map-options
      clearable
      :label="t('irregular_fund.due_month')"
      v-bind="errorProps('due_month')"
    />
    <category-picker
      v-model="form.category"
      clearable
      type="expense"
      :options="categories"
      :label="t('irregular_fund.category')"
      v-bind="errorProps('category_id')"
    />
  </form-dialog>
</template>
