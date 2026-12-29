<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Another purchase of the holding it is given: a day, the units and the price of one. */
import { computed, reactive } from 'vue';
import { api } from '../../api/client';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { today } from '../wizard/personal-loans/loansText';
import { readNumber } from './investText';

type Holding = components['schemas']['HoldingSnapshotResponse'];

const props = defineProps<{ holding: Holding | null }>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });

const FIELDS = ['purchased_on', 'units', 'unit_price'] as const;
const { clear, errorProps } = useFieldErrors(FIELDS, open);
const form = reactive({ date: '', units: '', price: '' });
const title = computed(() => t('investments.add_purchase_to', { name: props.holding?.name ?? '' }));

function reset(): void {
  clear();
  Object.assign(form, { date: today(), units: '', price: '' });
}

async function save(): Promise<boolean> {
  const holding = props.holding;
  if (holding === null) return false;
  clear();
  const { response } = await api.POST('/api/v1/holdings/{holding_id}/purchases', {
    params: { path: { holding_id: holding.id } },
    body: {
      purchased_on: form.date,
      units: readNumber(form.units),
      unit_price: readNumber(form.price),
    },
  });
  // 404 with no field: the holding went meanwhile; close and read the list again.
  const errored = FIELDS.some((name) => errorProps(name).error);
  if (!response.ok && (response.status !== 404 || errored)) return false;
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog v-model="open" :title="title" :save="save" :width="420" @reset="reset">
    <q-input
      v-model="form.date"
      type="date"
      stack-label
      :label="t('investments.date')"
      v-bind="errorProps('purchased_on')"
    />
    <q-input
      v-model="form.units"
      inputmode="decimal"
      autocomplete="off"
      :label="t('investments.units')"
      v-bind="errorProps('units')"
    />
    <q-input
      v-model="form.price"
      inputmode="decimal"
      autocomplete="off"
      :label="t('investments.unit_price')"
      v-bind="errorProps('unit_price')"
    />
  </form-dialog>
</template>
