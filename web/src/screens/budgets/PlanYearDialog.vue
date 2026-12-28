<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * A category's whole year at once: one amount for every month, or a yearly total
 * that the API splits over the twelve months so that they add up to it.
 */
import { Notify } from 'quasar';
import { computed, reactive } from 'vue';
import { api } from '../../api/client';
import AmountField from '../../components/AmountField.vue';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import { t } from '../../i18n';
import { figures } from './budgetText';

export interface YearTarget {
  readonly categoryId: number;
  readonly name: string;
  readonly year: number;
  readonly mode: 'months' | 'yearly';
  /** What the field starts with: the recurring amount, or the year's total. */
  readonly amount: string;
}

const props = defineProps<{ target: YearTarget | null }>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });
const form = reactive({ amount: '' });
const { clear, errorProps } = useFieldErrors(['amount', 'yearly_total'], open);
const yearly = computed(() => props.target?.mode === 'yearly');

function reset(): void {
  clear();
  form.amount = props.target?.amount ?? '0';
}

function send(target: YearTarget) {
  const key = { category_id: target.categoryId, year: target.year };
  return target.mode === 'yearly'
    ? api.PUT('/api/v1/budgets/plan/yearly-total', {
        body: { ...key, yearly_total: form.amount },
      })
    : api.PUT('/api/v1/budgets/plan/months', { body: { ...key, amount: form.amount } });
}

async function save(): Promise<boolean> {
  const target = props.target;
  if (target === null) return true;
  clear();
  const { data, response } = await send(target);
  if (!response.ok && response.status !== 404) return false;
  if (data !== undefined) {
    const message =
      target.mode === 'yearly'
        ? t('budget_plan.yearly_set', { amount: figures(data.months[0] ?? '0') })
        : t('budget_plan.monthly_set');
    Notify.create({ type: 'positive', message });
  }
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="target?.name ?? ''"
    :save="save"
    :width="288"
    :action="{
      label: yearly ? t('budget_plan.distribute_evenly') : t('budget_plan.apply_all'),
    }"
    @reset="reset"
  >
    <div v-if="!yearly" class="k-muted spa-text-small">{{ t('budget_plan.set_all_hint') }}</div>
    <amount-field
      v-model="form.amount"
      :label="yearly ? t('budget_plan.yearly_total') : t('budget_plan.monthly_amount_pln')"
      v-bind="errorProps(yearly ? 'yearly_total' : 'amount')"
    />
    <div v-if="yearly" class="k-muted spa-text-small">{{ t('budget_plan.yearly_split_hint') }}</div>
  </form-dialog>
</template>
