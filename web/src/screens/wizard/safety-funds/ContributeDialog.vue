<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Money into a goal from another account (KAL-GOL-002); dated today by the server. */
import { Notify } from 'quasar';
import { computed, reactive } from 'vue';
import { api } from '../../../api/client';
import AmountField from '../../../components/AmountField.vue';
import { useFieldErrors } from '../../../components/fieldErrors';
import FormDialog from '../../../components/FormDialog.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { otherAccounts } from './fundText';

type Schemas = components['schemas'];

const props = defineProps<{
  fund: Schemas['ReserveFundCard'] | null;
  accounts: readonly Schemas['AccountResponse'][];
}>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });

const FIELDS = ['amount', 'from_account_id'] as const;
const { clear, errorProps } = useFieldErrors(FIELDS, open);
const form = reactive({ amount: '', from: null as number | null });
const options = computed(() => otherAccounts(props.accounts, props.fund));

function reset(): void {
  clear();
  form.amount = '';
  form.from = options.value[0]?.value ?? null;
}

async function save(): Promise<boolean> {
  const fund = props.fund;
  if (fund === null) return true;
  clear();
  const { response } = await api.POST('/api/v1/reserve-funds/{fund_id}/contribute', {
    params: { path: { fund_id: fund.id } },
    body: {
      amount: form.amount,
      from_account_id: form.from ?? 0,
      description: t('safety_funds.contribution_description', { name: fund.name }),
    },
  });
  if (!response.ok && response.status !== 404) return false;
  if (response.ok) Notify.create({ type: 'positive', message: t('safety_funds.contributed') });
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="t('safety_funds.contribute_title', { name: fund?.name ?? '' })"
    :save="save"
    :width="420"
    :action="{ label: t('safety_funds.contribute'), icon: 'savings' }"
    @reset="reset"
  >
    <amount-field
      v-model="form.amount"
      :label="t('safety_funds.contribute_amount')"
      v-bind="errorProps('amount')"
    />
    <q-select
      v-model="form.from"
      :options="options"
      emit-value
      map-options
      :label="t('safety_funds.contribute_from')"
      v-bind="errorProps('from_account_id')"
    />
  </form-dialog>
</template>
