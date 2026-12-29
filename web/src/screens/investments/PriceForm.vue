<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The price of one unit on a day. It starts from the holding's price today; a second
 * price on the same day replaces the first, which the API does.
 */
import { computed, reactive } from 'vue';
import { api } from '../../api/client';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { today } from '../wizard/personal-loans/loansText';
import { plainNumber, readNumber } from './investText';

type Holding = components['schemas']['HoldingSnapshotResponse'];

const props = defineProps<{ holding: Holding | null }>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });

const FIELDS = ['valued_on', 'unit_price'] as const;
const { clear, errorProps } = useFieldErrors(FIELDS, open);
const form = reactive({ date: '', price: '' });
const title = computed(() => t('investments.update_price_of', { name: props.holding?.name ?? '' }));

function reset(): void {
  clear();
  Object.assign(form, { date: today(), price: plainNumber(props.holding?.unit_price ?? '') });
}

async function save(): Promise<boolean> {
  const holding = props.holding;
  if (holding === null) return false;
  clear();
  const { response } = await api.POST('/api/v1/holdings/{holding_id}/valuations', {
    params: { path: { holding_id: holding.id } },
    body: { valued_on: form.date, unit_price: readNumber(form.price) },
  });
  const errored = FIELDS.some((name) => errorProps(name).error);
  if (!response.ok && (response.status !== 404 || errored)) return false;
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog v-model="open" :title="title" :save="save" :width="420" @reset="reset">
    <div class="spa-text-body k-muted">{{ t('investments.update_price_hint') }}</div>
    <q-input
      v-model="form.date"
      type="date"
      stack-label
      :label="t('investments.date')"
      v-bind="errorProps('valued_on')"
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
