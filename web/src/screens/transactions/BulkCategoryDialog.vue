<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** One category for every ticked row, all or none (`POST /transactions/bulk/category`). */
import { Notify } from 'quasar';
import { ref } from 'vue';
import { api } from '../../api/client';
import CategoryPicker from '../../components/CategoryPicker.vue';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';

type Option = components['schemas']['CategoryOption'];

const props = defineProps<{
  ids: readonly number[];
  type: Option['type'];
  options: readonly Option[];
}>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });
const category = ref<number | null>(null);
const { clear, errorProps } = useFieldErrors(['category_id'], open);

function reset(): void {
  clear();
  category.value = null;
}

async function save(): Promise<boolean> {
  clear();
  if (category.value === null) return false;
  const { data, response } = await api.POST('/api/v1/transactions/bulk/category', {
    body: { transaction_ids: [...props.ids], category_id: category.value },
  });
  if (data !== undefined) {
    const message = t('transactions.category_assigned', { count: data.updated_count });
    Notify.create({ type: 'positive', message });
  }
  // A row deleted meanwhile (404): nothing changed, and the ledger shows what is left.
  if (!response.ok && response.status !== 404) return false;
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="t('transactions.change_category_title')"
    :save="save"
    :width="420"
    :action="{ label: t('transactions.change_category_apply'), disable: category === null }"
    @reset="reset"
  >
    <div class="k-muted spa-text-small">
      {{ t('transactions.change_category_hint', { count: ids.length }) }}
    </div>
    <category-picker
      v-model="category"
      :options="options"
      :type="type"
      v-bind="errorProps('category_id')"
    />
  </form-dialog>
</template>
