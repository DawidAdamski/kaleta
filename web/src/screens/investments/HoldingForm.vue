<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * A new holding with its first purchase. The currency starts as the member's own; the
 * API strips the name, writes the currency in capitals and refuses at the field.
 */
import { reactive } from 'vue';
import { api } from '../../api/client';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import { t } from '../../i18n';
import { useSessionStore } from '../../stores/session';
import { today } from '../wizard/personal-loans/loansText';
import { KINDS, type Kind, readNumber } from './investText';

const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });
const session = useSessionStore();

const FIELDS = [
  'name',
  'symbol',
  'kind',
  'currency',
  'first_purchase.purchased_on',
  'first_purchase.units',
  'first_purchase.unit_price',
] as const;
const { clear, errorProps } = useFieldErrors(FIELDS, open);

const form = reactive({
  name: '',
  symbol: '',
  kind: 'etf' as Kind,
  currency: '',
  date: '',
  units: '',
  price: '',
});
const kinds = KINDS.map((kind) => ({ value: kind.value, label: t(kind.key) }));

function reset(): void {
  clear();
  Object.assign(form, {
    name: '',
    symbol: '',
    kind: 'etf',
    currency: session.session?.currency ?? '',
    date: today(),
    units: '',
    price: '',
  });
}

async function save(): Promise<boolean> {
  clear();
  const { response } = await api.POST('/api/v1/holdings/', {
    body: {
      name: form.name,
      symbol: form.symbol,
      kind: form.kind,
      currency: form.currency,
      note: '',
      first_purchase: {
        purchased_on: form.date,
        units: readNumber(form.units),
        unit_price: readNumber(form.price),
      },
    },
  });
  if (!response.ok) return false;
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="t('investments.add_holding')"
    :save="save"
    :width="460"
    @reset="reset"
  >
    <q-input
      v-model="form.name"
      :label="t('investments.name')"
      maxlength="100"
      v-bind="errorProps('name')"
    />
    <q-input
      v-model="form.symbol"
      :label="t('investments.symbol')"
      maxlength="20"
      v-bind="errorProps('symbol')"
    />
    <q-select
      v-model="form.kind"
      :options="kinds"
      emit-value
      map-options
      :label="t('investments.kind')"
      v-bind="errorProps('kind')"
    />
    <q-input
      v-model="form.currency"
      :label="t('investments.currency')"
      maxlength="3"
      v-bind="errorProps('currency')"
    />
    <div class="spa-text-small k-muted">{{ t('investments.first_purchase') }}</div>
    <q-input
      v-model="form.date"
      type="date"
      stack-label
      :label="t('investments.date')"
      v-bind="errorProps('first_purchase.purchased_on')"
    />
    <q-input
      v-model="form.units"
      inputmode="decimal"
      autocomplete="off"
      :label="t('investments.units')"
      v-bind="errorProps('first_purchase.units')"
    />
    <q-input
      v-model="form.price"
      inputmode="decimal"
      autocomplete="off"
      :label="t('investments.unit_price')"
      v-bind="errorProps('first_purchase.unit_price')"
    />
  </form-dialog>
</template>
