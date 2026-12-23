<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * A new what-if: a label, a date and an amount, below zero for money going out.
 * The API keeps it with this browser's Forecast page, or says at the field what is wrong.
 */
import { ref } from 'vue';
import { api } from '../../api/client';
import AmountField from '../../components/AmountField.vue';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';

type Settings = components['schemas']['ForecastSettings-Output'];

const props = defineProps<{ defaultDate: string }>();
const emit = defineEmits<{ added: [settings: Settings] }>();
const open = defineModel<boolean>({ required: true });

const label = ref('');
const date = ref('');
const amount = ref('0.00');
const { clear, errorProps } = useFieldErrors(['label', 'date', 'amount'], open);

function reset(): void {
  clear();
  label.value = '';
  date.value = props.defaultDate;
  amount.value = '0.00';
}

async function save(): Promise<boolean> {
  clear();
  const { data } = await api.POST('/api/v1/forecast/scenarios', {
    body: { label: label.value, date: date.value, amount: amount.value },
  });
  if (data === undefined) return false;
  emit('added', data);
  return true;
}
</script>

<template>
  <form-dialog v-model="open" :title="t('forecast.scenario_add')" :save="save" @reset="reset">
    <q-input v-model="label" :label="t('forecast.scenario_label')" v-bind="errorProps('label')" />
    <q-input v-model="date" type="date" :label="t('common.date')" v-bind="errorProps('date')" />
    <amount-field
      v-model="amount"
      signed
      :label="t('forecast.scenario_amount')"
      v-bind="errorProps('amount')"
    />
  </form-dialog>
</template>
