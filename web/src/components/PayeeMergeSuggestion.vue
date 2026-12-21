<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Payees that look alike: whom to keep, an optional new name, and the merge itself. */
import { Notify } from 'quasar';
import { computed, ref } from 'vue';
import { api } from '../api/client';
import type { components } from '../generated/api';
import { t } from '../i18n';
import ConfirmDialog from './ConfirmDialog.vue';
import { useFieldErrors } from './fieldErrors';

const props = defineProps<{
  group: components['schemas']['PayeeGroupResponse'];
  /** A line over the payees: why they are suggested. */
  caption?: string;
  /** Offers "Not the same", which emits `dismiss`. */
  dismissible?: boolean;
}>();
/** `changed`: read the payees again, because the merge ran or somebody else was faster. */
const emit = defineEmits<{ changed: []; dismiss: [] }>();

const keeperId = ref(props.group.keeper_id);
const newName = ref('');
const asking = ref(false);
const merging = ref(false);
/** The suggestion stays until the page has read its list again. */
const merged = ref(false);
const { clear, errorProps } = useFieldErrors(['new_name'], merging);

const keepers = computed(() =>
  props.group.items.map((payee) => ({
    value: payee.id,
    label: `${payee.name} (${payee.transaction_count})`,
  })),
);

const question = computed(() => {
  const count = props.group.items.length - 1;
  return `${t('payees.merge_loses_details')} ${t('housekeeping.merge_confirm_body', { count })}`;
});

async function merge(): Promise<void> {
  if (merging.value) return;
  clear();
  merging.value = true;
  const merge_ids = props.group.items.map(({ id }) => id).filter((id) => id !== keeperId.value);
  const { data, response } = await api.POST('/api/v1/payees/merge', {
    body: { keep_id: keeperId.value, merge_ids, new_name: newName.value },
  });
  merging.value = false;
  if (data !== undefined) {
    merged.value = true;
    const count = data.deleted ?? 0;
    Notify.create({ type: 'positive', message: t('housekeeping.merged_payees', { count }) });
  }
  if (response.ok || response.status === 404) emit('changed');
}
</script>

<template>
  <div class="suggestion" data-merge-suggestion>
    <div v-if="caption" class="spa-text-small k-muted">{{ caption }}</div>
    <div v-for="payee in group.items" :key="payee.id" class="suggestion-row">
      <div class="suggestion-name spa-text-body">{{ payee.name }}</div>
      <div class="suggestion-count spa-text-small k-muted">
        {{ t('housekeeping.transaction_count', { count: payee.transaction_count }) }}
      </div>
    </div>
    <div class="suggestion-controls">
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
      <q-input
        v-model="newName"
        class="spa-grow"
        dense
        outlined
        maxlength="200"
        :label="t('housekeeping.new_name_label')"
        :placeholder="t('housekeeping.new_name_placeholder')"
        v-bind="errorProps('new_name')"
      />
      <q-btn
        unelevated
        color="primary"
        icon="merge_type"
        :label="t('housekeeping.merge')"
        :disable="merging || merged"
        @click="asking = true"
      />
      <q-btn
        v-if="dismissible"
        flat
        color="primary"
        icon="call_split"
        :label="t('housekeeping.proposal_dismiss')"
        @click="$emit('dismiss')"
      />
    </div>
    <confirm-dialog
      v-model="asking"
      :title="t('housekeeping.merge_confirm_title')"
      :question="question"
      :action="{ label: t('housekeeping.merge_confirm_confirm'), icon: 'merge_type' }"
      @confirm="merge"
    />
  </div>
</template>

<style scoped>
.suggestion {
  margin-top: 12px;
  padding: 12px;
  border: 1px solid rgb(226 232 240 / 30%);
  border-radius: 4px;
}
.suggestion-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 4px 0;
}
.suggestion-name {
  flex: 1;
  overflow-wrap: anywhere;
}
.suggestion-count {
  width: 128px;
  text-align: right;
}
.suggestion-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-top: 8px;
}
/* On a phone each field gets a line of its own, wide enough to read. */
.suggestion-controls > .q-field {
  min-width: 200px;
}
</style>
