<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** A commitment's new amount: a subscription's charge, or an item's yearly amount. */
import { Notify } from 'quasar';
import { computed, ref } from 'vue';
import { api } from '../../../api/client';
import AmountField from '../../../components/AmountField.vue';
import { useFieldErrors } from '../../../components/fieldErrors';
import FormDialog from '../../../components/FormDialog.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';

type Commitment = components['schemas']['Commitment'];

const props = defineProps<{ commitment: Commitment | null }>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });

const { clear, errorProps } = useFieldErrors(['amount'] as const, open);
const amount = ref('');

const title = computed(() => {
  const row = props.commitment;
  if (row === null) return '';
  return row.kind === 'subscription'
    ? t('annual_review.adjust_subscription', { name: row.name })
    : t('annual_review.adjust_irregular_item', { name: row.name });
});

function reset(): void {
  clear();
  amount.value = props.commitment?.amount ?? '';
}

async function save(): Promise<boolean> {
  const row = props.commitment;
  if (row === null) return false;
  clear();
  const { response } = await api.PUT('/api/v1/annual-review/commitments/{kind}/{commitment_id}', {
    params: { path: { kind: row.kind, commitment_id: row.id } },
    body: { amount: amount.value },
  });
  // 404: it is no longer under review; close and read the list again.
  if (!response.ok && response.status !== 404) return false;
  if (response.ok) {
    Notify.create({ type: 'positive', message: t('annual_review.adjusted', { name: row.name }) });
  }
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog v-model="open" :title="title" :save="save" :width="380" @reset="reset">
    <amount-field
      v-model="amount"
      :label="t('annual_review.new_amount')"
      v-bind="errorProps('amount')"
    />
  </form-dialog>
</template>
