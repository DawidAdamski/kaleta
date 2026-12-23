<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** One month of one category. 0 or nothing removes it; below 0 the API takes as 0. */
import { reactive } from 'vue';
import { api } from '../../api/client';
import AmountField from '../../components/AmountField.vue';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import { t } from '../../i18n';
import { monthShort } from './budgetText';

export interface CellTarget {
  readonly categoryId: number;
  readonly name: string;
  readonly year: number;
  readonly month: number;
  readonly planned: string | null | undefined;
}

const props = defineProps<{ target: CellTarget | null }>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });
const form = reactive({ amount: '' });
const { clear, errorProps } = useFieldErrors(['amount'], open);

function reset(): void {
  clear();
  form.amount = props.target?.planned ?? '0';
}

async function save(): Promise<boolean> {
  const target = props.target;
  if (target === null) return true;
  clear();
  const { response } = await api.PUT('/api/v1/budgets/plan/cell', {
    body: {
      category_id: target.categoryId,
      year: target.year,
      month: target.month,
      amount: form.amount.trim() === '' ? '0' : form.amount,
    },
  });
  // 404: the category is gone, so there is nothing left to plan.
  if (!response.ok && response.status !== 404) return false;
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="target ? `${target.name} — ${monthShort(target.month)} ${target.year}` : ''"
    :save="save"
    :width="288"
    @reset="reset"
  >
    <amount-field
      v-model="form.amount"
      :label="t('budgets.amount_pln')"
      v-bind="errorProps('amount')"
    />
    <div class="k-muted spa-text-small">{{ t('budget_plan.set_zero_hint') }}</div>
  </form-dialog>
</template>
