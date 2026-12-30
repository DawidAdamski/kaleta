<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Saves the query in hand under a name, as a new saved report. A blank name is
 * refused at the field (`reports.name_required`) and the dialog keeps what was typed.
 */
import { ref } from 'vue';
import { api } from '../../../api/client';
import FormDialog from '../../../components/FormDialog.vue';
import { useFieldErrors } from '../../../components/fieldErrors';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import type { Config } from './builderText';

type Saved = components['schemas']['SavedReportResponse'];

const props = defineProps<{ query: Config; name: string }>();
const emit = defineEmits<{ saved: [report: Saved] }>();
const open = defineModel<boolean>({ required: true });
const typed = ref('');
const { clear, errorProps } = useFieldErrors(['name'] as const, open);

function reset(): void {
  clear();
  typed.value = props.name;
}

async function save(): Promise<boolean> {
  clear();
  const { data } = await api.POST('/api/v1/reports/saved', {
    body: { name: typed.value, config: props.query },
  });
  if (data === undefined) return false;
  emit('saved', data);
  return true;
}
</script>

<template>
  <form-dialog v-model="open" :title="t('reports.save')" :save="save" :width="384" @reset="reset">
    <q-input
      v-model="typed"
      autofocus
      :label="t('reports.report_name')"
      :placeholder="t('reports.name_placeholder')"
      v-bind="errorProps('name')"
    />
  </form-dialog>
</template>
