<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Adds an account, or edits the one it is given. What may be saved is the API's to say. */
import { Notify } from 'quasar';
import { computed, reactive } from 'vue';
import { api } from '../../api/client';
import AmountField from '../../components/AmountField.vue';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import type { components } from '../../generated/api';
import { accountCurrencies } from '../../generated/shared';
import { t } from '../../i18n';
import { sameAmount } from '../../money';
import { accountTypes, typeLabel, type Account, type Institution } from './accountGroups';

const props = defineProps<{ account: Account | null; institutions: readonly Institution[] }>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });

const FIELDS = ['name', 'type', 'currency', 'balance', 'institution_id'] as const;
const blank = {
  name: '',
  type: 'checking',
  currency: accountCurrencies.default,
  balance: '0.00',
  institution_id: null,
} as const;
const form = reactive<components['schemas']['AccountCreate'] & { balance: string }>({ ...blank });
const { clear, errorProps } = useFieldErrors(FIELDS, open);

const types = (Object.keys(accountTypes) as Account['type'][]).map((value) => ({
  value,
  label: typeLabel(value),
}));
/** With the account's own currency, which the API may have set to any other. */
const currencies = computed(() => [
  ...new Set<string>([...accountCurrencies.offered, props.account?.currency ?? form.currency]),
]);
const institutionOptions = computed(() => [
  { value: null, label: t('common.none') },
  ...props.institutions.map(({ id, name }) => ({ value: id, label: name })),
]);

function reset(): void {
  clear();
  const { name, type, currency, balance, institution_id } = props.account ?? blank;
  Object.assign(form, { name, type, currency, balance, institution_id });
}

/**
 * The balance goes along only when the member changed it: sent as it was, it would
 * undo a transaction that was added while the form was open.
 */
function changesOf(account: Account): components['schemas']['AccountUpdate'] {
  const { balance, ...rest } = form;
  return balance === '' || sameAmount(balance, account.balance) ? rest : { ...rest, balance };
}

function send() {
  return props.account === null
    ? api.POST('/api/v1/accounts/', { body: { ...form } })
    : api.PUT('/api/v1/accounts/{account_id}', {
        params: { path: { account_id: props.account.id } },
        body: changesOf(props.account),
      });
}

async function save(): Promise<boolean> {
  clear();
  const message = props.account === null ? t('accounts.created') : t('accounts.updated');
  const { response } = await send();
  // 404: the account was deleted meanwhile, so there is nothing left to edit.
  if (!response.ok && response.status !== 404) return false;
  if (response.ok) Notify.create({ type: 'positive', message });
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="account === null ? t('accounts.add') : t('accounts.edit')"
    :width="420"
    :save="save"
    @reset="reset"
  >
    <q-input v-model="form.name" :label="`${t('common.name')} *`" v-bind="errorProps('name')" />
    <q-select
      v-model="form.type"
      :options="types"
      emit-value
      map-options
      :label="t('common.type')"
      v-bind="errorProps('type')"
    />
    <q-select
      v-model="form.currency"
      :options="currencies"
      :label="t('accounts.currency')"
      v-bind="errorProps('currency')"
    >
      <q-tooltip>{{ t('accounts.currency_hint') }}</q-tooltip>
    </q-select>
    <amount-field
      v-model="form.balance"
      signed
      :label="t('common.balance')"
      :hint="account === null ? undefined : t('accounts.balance_hint')"
      v-bind="errorProps('balance')"
    />
    <q-select
      v-model="form.institution_id"
      :options="institutionOptions"
      emit-value
      map-options
      :label="t('common.institution')"
      v-bind="errorProps('institution_id')"
    />
  </form-dialog>
</template>
