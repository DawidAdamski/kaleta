<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** The note of one gift. The amount stays as it is; a blank note removes it. */
import { Notify } from 'quasar';
import { ref } from 'vue';
import { api } from '../../api/client';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';

export interface CellTarget {
  readonly cell: components['schemas']['GiftCellResponse'];
  readonly person: string;
  readonly occasion: string;
}

const props = defineProps<{ target: CellTarget | null }>();
const emit = defineEmits<{ changed: [grid: components['schemas']['GiftGrid'] | null] }>();
const open = defineModel<boolean>({ required: true });
const note = ref('');
const { clear, errorProps } = useFieldErrors(['note'], open);

function reset(): void {
  clear();
  note.value = props.target?.cell.note ?? '';
}

async function save(): Promise<boolean> {
  const target = props.target;
  if (target === null) return false;
  clear();
  const { data, response } = await api.PUT('/api/v1/gifts/cells/{cell_id}/note', {
    params: { path: { cell_id: target.cell.id } },
    body: { note: note.value },
  });
  if (data !== undefined) {
    Notify.create({ type: 'positive', message: t('gifts.note_saved') });
    emit('changed', data);
    return true;
  }
  if (response.status === 404) emit('changed', null);
  return response.status === 404;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="
      t('gifts.note_title', { person: target?.person ?? '', occasion: target?.occasion ?? '' })
    "
    :save="save"
    :width="420"
    @reset="reset"
  >
    <q-input
      v-model="note"
      :label="t('gifts.note')"
      outlined
      dense
      autofocus
      maxlength="200"
      v-bind="errorProps('note')"
    />
  </form-dialog>
</template>
