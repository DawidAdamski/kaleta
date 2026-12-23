<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The month's budgets in one dialog: give a category without one a budget, or change
 * the amount of one that has it (0 removes it). The month is the one the page shows.
 */
import { Notify } from 'quasar';
import { computed, reactive, ref, shallowRef } from 'vue';
import { api } from '../../api/client';
import AmountField from '../../components/AmountField.vue';
import { useFieldErrors } from '../../components/fieldErrors';
import IconButton from '../../components/IconButton.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';

type Month = components['schemas']['BudgetMonthResponse'];

const props = defineProps<{ year: number; month: number }>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });

const found = shallowRef<Month | null>(null);
const adding = reactive<{ categoryId: number | null; amount: string }>({
  categoryId: null,
  amount: '',
});
const amounts = reactive<Record<number, string>>({});
const saving = ref(false);
const { clear, errorProps } = useFieldErrors(['category_id', 'amount'], open);

const period = computed(() =>
  t('budgets.period_label', { month: String(props.month).padStart(2, '0'), year: props.year }),
);
const options = computed(() =>
  (found.value?.available ?? []).map((one) => ({ value: one.id, label: one.label })),
);

async function load(): Promise<void> {
  clear();
  found.value = null;
  const { data } = await api.GET('/api/v1/budgets/month', {
    params: { query: { year: props.year, month: props.month } },
  });
  if (data === undefined) return;
  found.value = data;
  adding.categoryId = data.available[0]?.id ?? null;
  adding.amount = '';
  for (const row of data.budgets) amounts[row.category_id] = row.budget_amount;
}

/** Saved: say so, close, and let the page read its months again. */
function done(): void {
  Notify.create({ type: 'positive', message: t('budgets.saved') });
  open.value = false;
  emit('changed');
}

async function once(write: () => Promise<boolean>): Promise<void> {
  if (saving.value) return;
  saving.value = true;
  try {
    if (await write()) done();
  } finally {
    saving.value = false;
  }
}

async function add(): Promise<boolean> {
  clear();
  const { response } = await api.POST('/api/v1/budgets/month', {
    body: {
      category_id: adding.categoryId ?? 0,
      year: props.year,
      month: props.month,
      amount: adding.amount,
    },
  });
  return response.ok;
}

async function change(categoryId: number): Promise<boolean> {
  const { response } = await api.PUT('/api/v1/budgets/plan/cell', {
    body: {
      category_id: categoryId,
      year: props.year,
      month: props.month,
      amount: amounts[categoryId] || '0',
    },
  });
  return response.ok;
}
</script>

<template>
  <q-dialog v-model="open" :aria-label="t('budgets.edit')" @before-show="load">
    <q-card class="month-card">
      <div>
        <h2 class="spa-text-heading month-title">{{ t('budgets.edit') }}</h2>
        <div class="k-muted spa-text-body">{{ period }}</div>
      </div>
      <template v-if="found !== null">
        <form v-if="options.length" class="month-form" novalidate @submit.prevent="once(add)">
          <div class="spa-text-body spa-strong">{{ t('budgets.add_category_budget') }}</div>
          <q-select
            v-model="adding.categoryId"
            :options="options"
            emit-value
            map-options
            :label="t('common.category')"
            v-bind="errorProps('category_id')"
          />
          <amount-field
            v-model="adding.amount"
            :label="t('budgets.amount_pln')"
            v-bind="errorProps('amount')"
          />
          <div>
            <q-btn color="primary" type="submit" :label="t('common.save')" :loading="saving" />
          </div>
        </form>
        <div v-else class="k-muted spa-text-body">{{ t('budgets.all_budgeted') }}</div>

        <template v-if="found.budgets.length">
          <q-separator />
          <div class="spa-text-body spa-strong">{{ t('budgets.edit_existing') }}</div>
          <form
            v-for="row in found.budgets"
            :key="row.category_id"
            class="month-row"
            novalidate
            @submit.prevent="once(() => change(row.category_id))"
          >
            <span class="spa-text-body spa-grow">{{ row.category_name }}</span>
            <amount-field
              :model-value="amounts[row.category_id] ?? ''"
              dense
              class="month-amount"
              :aria-label="row.category_name"
              @update:model-value="(typed: string) => (amounts[row.category_id] = typed)"
            />
            <icon-button
              icon="save"
              color="primary"
              :name="t('common.save')"
              :tooltip="false"
              type="submit"
            />
          </form>
        </template>
      </template>
      <div class="spa-dialog-actions">
        <q-btn v-close-popup flat color="primary" :label="t('common.close')" />
      </div>
    </q-card>
  </q-dialog>
</template>

<style scoped>
.month-card {
  display: flex;
  flex-direction: column;
  gap: 16px;
  width: 384px;
  max-width: 100%;
  padding: 16px;
}
.month-title {
  margin: 0;
}
.month-form {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.month-row {
  display: flex;
  align-items: center;
  gap: 8px;
}
.month-amount {
  width: 128px;
}
</style>
