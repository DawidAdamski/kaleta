<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Which ledger row paid for a purchase. The choices are the API's newest unlinked
 * outflows, read by the screen before this opens; a refusal shows at the picker.
 * "Save" waits until one is chosen.
 */
import { computed, ref, shallowRef } from 'vue';
import { api } from '../../api/client';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { moneyText } from './investText';

type Candidate = components['schemas']['ContributionCandidate'];
type Option = { value: number; label: string };

const props = defineProps<{ purchaseId: number | null; candidates: readonly Candidate[] }>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });

const FIELDS = ['transaction_id'] as const;
const { clear, errorProps } = useFieldErrors(FIELDS, open);
const chosen = ref<number | null>(null);
const typed = shallowRef('');

/** `2026-12-01 · Przelew do biura · 1 000.00 PLN`, as the old picker wrote a row. */
const options = computed<Option[]>(() =>
  props.candidates.map((candidate) => ({
    value: candidate.id,
    label: [
      candidate.date,
      candidate.description || '—',
      moneyText(candidate.amount, candidate.currency),
    ].join(' · '),
  })),
);
const shown = computed(() => {
  const wanted = typed.value.toLocaleLowerCase();
  return options.value.filter((option) => option.label.toLocaleLowerCase().includes(wanted));
});
const picked = computed(() => options.value.find((o) => o.value === chosen.value) ?? null);

function filter(text: string, update: (apply: () => void) => void): void {
  update(() => {
    typed.value = text;
  });
}

function reset(): void {
  clear();
  typed.value = '';
  chosen.value = null;
}

async function save(): Promise<boolean> {
  const purchaseId = props.purchaseId;
  const transactionId = chosen.value;
  if (purchaseId === null || transactionId === null) return false;
  clear();
  const { response } = await api.PUT('/api/v1/holdings/purchases/{purchase_id}/contribution', {
    params: { path: { purchase_id: purchaseId } },
    body: { transaction_id: transactionId },
  });
  const errored = FIELDS.some((name) => errorProps(name).error);
  if (!response.ok && (response.status !== 404 || errored)) return false;
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="t('investments.link_title')"
    :save="save"
    :width="480"
    :action="{ label: t('common.save'), disable: chosen === null }"
    @reset="reset"
  >
    <div class="spa-text-body k-muted">{{ t('investments.link_body') }}</div>
    <q-select
      :model-value="picked"
      :options="shown"
      use-input
      input-debounce="0"
      :label="t('investments.link_pick')"
      v-bind="errorProps('transaction_id')"
      @filter="filter"
      @update:model-value="(option: Option | null) => (chosen = option?.value ?? null)"
    />
  </form-dialog>
</template>
