<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Merges the selected payees into the one that is kept. */
import { Notify } from 'quasar';
import { computed, ref, shallowRef } from 'vue';
import { api } from '../../api/client';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';

const props = defineProps<{
  payees: readonly components['schemas']['PayeeListItemResponse'][];
}>();
const emit = defineEmits<{ merged: []; changed: [] }>();
const open = defineModel<boolean>({ required: true });
/** Those the dialog was opened for: the selection is empty before it has closed. */
const merging = shallowRef(props.payees);
const keepId = ref<number | null>(null);
const newName = ref('');
const { clear, errorProps } = useFieldErrors(['new_name'], open);

const options = computed(() => merging.value.map(({ id, name }) => ({ value: id, label: name })));

function reset(): void {
  clear();
  merging.value = props.payees;
  keepId.value = merging.value[0]?.id ?? null;
  newName.value = '';
}

async function merge(): Promise<boolean> {
  if (keepId.value === null) return false;
  clear();
  const merge_ids = merging.value.map(({ id }) => id).filter((id) => id !== keepId.value);
  const { response } = await api.POST('/api/v1/payees/merge', {
    body: { keep_id: keepId.value, merge_ids, new_name: newName.value },
  });
  if (response.ok) {
    Notify.create({ type: 'positive', message: t('payees.merged') });
    emit('merged');
  }
  // 404: one of the payees is gone, and nothing was merged. The list has to show it before another try.
  if (response.status === 404) emit('changed');
  return response.ok || response.status === 404;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :width="440"
    :title="t('payees.merge_title')"
    :action="{ label: t('payees.merge_confirm'), icon: 'merge' }"
    :save="merge"
    @reset="reset"
  >
    <div class="spa-text-body k-muted">
      {{ t('payees.merge_hint') }} {{ t('payees.merge_loses_details') }}
    </div>
    <q-select
      v-model="keepId"
      emit-value
      map-options
      :options="options"
      :label="t('payees.merge_keep')"
    />
    <q-input
      v-model="newName"
      class="merge-name"
      maxlength="200"
      :label="t('housekeeping.new_name_label')"
      :placeholder="t('housekeeping.new_name_placeholder')"
      v-bind="errorProps('new_name')"
    />
  </form-dialog>
</template>

<style scoped>
.merge-name {
  margin-bottom: 4px;
}
</style>
