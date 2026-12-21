<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts" generic="Item extends { readonly id: number }">
/** Rows that look like one: shows each, asks which to keep, and merges the others into it. */
import { computed, ref } from 'vue';
import ConfirmDialog from '../../components/ConfirmDialog.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';

const props = defineProps<{
  group: { readonly keeper_id: number; readonly items: readonly Item[] };
  /** How the list of rows to keep names one. */
  nameOf: (item: Item) => string;
  /** Said before the question, when a merge loses more than the rows. */
  note?: string;
  /** Resolves when the page shows the result; until then the button is off. */
  merge: (body: components['schemas']['DuplicateMerge']) => Promise<void>;
}>();
defineSlots<{ row(props: { item: Item }): unknown }>();

const keeperId = ref(props.group.keeper_id);
const asking = ref(false);
const merging = ref(false);

const keepers = computed(() =>
  props.group.items.map((item) => ({ value: item.id, label: props.nameOf(item) })),
);
const question = computed(() => {
  const body = t('housekeeping.merge_confirm_body', { count: props.group.items.length - 1 });
  return props.note ? `${props.note} ${body}` : body;
});

async function run(): Promise<void> {
  if (merging.value) return;
  merging.value = true;
  const merge_ids = props.group.items.map(({ id }) => id).filter((id) => id !== keeperId.value);
  await props.merge({ keep_id: keeperId.value, merge_ids });
  merging.value = false;
}
</script>

<template>
  <div class="merge-group">
    <div v-for="item in group.items" :key="item.id" class="merge-group-row">
      <slot name="row" :item="item" />
    </div>
    <div class="merge-group-controls">
      <q-select
        v-model="keeperId"
        class="spa-grow"
        dense
        outlined
        emit-value
        map-options
        :options="keepers"
        :label="t('housekeeping.keeper_label')"
      />
      <q-btn
        unelevated
        color="primary"
        icon="merge_type"
        :label="t('housekeeping.merge')"
        :disable="merging"
        @click="asking = true"
      />
    </div>
    <confirm-dialog
      v-model="asking"
      :title="t('housekeeping.merge_confirm_title')"
      :question="question"
      :action="{ label: t('housekeeping.merge_confirm_confirm'), icon: 'merge_type' }"
      @confirm="run"
    />
  </div>
</template>

<style scoped>
.merge-group {
  margin-top: 12px;
  padding: 12px;
  border: 1px solid rgb(226 232 240 / 30%);
  border-radius: 4px;
}
.merge-group-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 12px;
  padding: 4px 0;
}
.merge-group-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-top: 8px;
}
.merge-group-controls > .q-field {
  min-width: 200px;
}
</style>
