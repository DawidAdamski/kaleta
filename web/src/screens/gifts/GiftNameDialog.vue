<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Renames a person or an occasion. A name taken or left blank is refused at the field. */
import { ref } from 'vue';
import { api } from '../../api/client';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';

export interface LaneTarget {
  readonly lanes: 'people' | 'occasions';
  readonly lane: components['schemas']['GiftLaneResponse'];
}

const props = defineProps<{ target: LaneTarget | null }>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });
const name = ref('');
const { clear, errorProps } = useFieldErrors(['name'], open);

function reset(): void {
  clear();
  name.value = props.target?.lane.name ?? '';
}

async function save(): Promise<boolean> {
  const target = props.target;
  if (target === null) return false;
  clear();
  const { data, response } = await api.PUT('/api/v1/gifts/{lanes}/{lane_id}', {
    params: { path: { lanes: target.lanes, lane_id: target.lane.id } },
    body: { name: name.value },
  });
  // Gone meanwhile: close and read the grid again.
  if (data !== undefined || response.status === 404) emit('changed');
  return data !== undefined || response.status === 404;
}
</script>

<template>
  <form-dialog v-model="open" :title="t('gifts.rename')" :save="save" :width="420" @reset="reset">
    <q-input
      v-model="name"
      :label="t('gifts.name')"
      outlined
      dense
      autofocus
      maxlength="100"
      v-bind="errorProps('name')"
    />
  </form-dialog>
</template>
