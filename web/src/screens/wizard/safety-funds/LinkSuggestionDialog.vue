<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Links a suggested source to an item the fund has already (KAL-IRR-011). */
import { Notify } from 'quasar';
import { computed, ref } from 'vue';
import { api } from '../../../api/client';
import { useFieldErrors } from '../../../components/fieldErrors';
import FormDialog from '../../../components/FormDialog.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';

type Schemas = components['schemas'];

const props = defineProps<{
  fundId: number;
  suggestion: Schemas['IrregularSuggestion'] | null;
  items: readonly Schemas['IrregularItemResponse'][];
}>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });

const FIELDS = ['item_id'] as const;
const { clear, errorProps } = useFieldErrors(FIELDS, open);
/** Only an item that reserves for no schedule yet can take one. */
const options = computed(() =>
  props.items
    .filter((item) => item.source_subscription_id == null && item.source_planned_id == null)
    .map((item) => ({ value: item.id, label: item.name })),
);
const item = ref<number | null>(null);

function reset(): void {
  clear();
  item.value = options.value[0]?.value ?? null;
}

async function save(): Promise<boolean> {
  const suggestion = props.suggestion;
  if (suggestion === null || item.value === null) return true;
  clear();
  const { response } = await api.POST('/api/v1/reserve-funds/{fund_id}/suggestions/link', {
    params: { path: { fund_id: props.fundId } },
    body: {
      source_kind: suggestion.source_kind,
      source_id: suggestion.source_id,
      item_id: item.value,
    },
  });
  if (!response.ok && response.status !== 404) return false;
  if (response.ok)
    Notify.create({ type: 'positive', message: t('irregular_fund.suggestion_linked') });
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="t('irregular_fund.link_title', { name: suggestion?.name ?? '' })"
    :save="save"
    :width="420"
    :action="{ label: t('common.save'), disable: options.length === 0 }"
    @reset="reset"
  >
    <q-select
      v-if="options.length"
      v-model="item"
      :options="options"
      emit-value
      map-options
      :label="t('irregular_fund.link_item')"
      v-bind="errorProps('item_id')"
    />
    <div v-else class="spa-text-body k-muted">{{ t('irregular_fund.link_none') }}</div>
  </form-dialog>
</template>
