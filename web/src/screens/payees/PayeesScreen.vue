<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { Notify, type QTableColumn } from 'quasar';
import { computed, ref, shallowRef } from 'vue';
import { api } from '../../api/client';
import { useList } from '../../api/list';
import ConfirmDialog from '../../components/ConfirmDialog.vue';
import DataTable from '../../components/DataTable.vue';
import EmptyList from '../../components/EmptyList.vue';
import LoadFailed from '../../components/LoadFailed.vue';
import PageTitle from '../../components/PageTitle.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { useSessionStore } from '../../stores/session';
import MergeDialog from './MergeDialog.vue';
import MergeSuggestions from './MergeSuggestions.vue';
import PayeeForm from './PayeeForm.vue';
import PayeeRow from './PayeeRow.vue';

type Payee = components['schemas']['PayeeListItemResponse'];

const max_distance = useSessionStore().current().payee_dedupe_max_distance;
const { items: payees, failed, reload } = useList(() => api.GET('/api/v1/payees/'));
const lookAlikes = useList(() =>
  api.GET('/api/v1/payees/look-alikes', { params: { query: { max_distance } } }),
);
const groups = lookAlikes.items;
/** The card stands over the table, so neither is shown until both are known. */
const ready = computed(() => groups.value !== null || lookAlikes.failed.value);

/** After a payee came, went or changed its name. */
async function reloadAll(): Promise<void> {
  await Promise.all([reload(), lookAlikes.reload()]);
}

const columns: QTableColumn<Payee>[] = [
  { name: 'name', label: t('payees.name'), field: 'name', align: 'left', sortable: true },
  { name: 'identities', label: t('payees.identities'), field: 'identities', align: 'left' },
  { name: 'count', label: t('payees.tx_count'), field: 'transaction_count', align: 'right' },
  { name: 'notes', label: t('payees.notes'), field: 'notes', align: 'left' },
  { name: 'actions', label: '', field: 'id', align: 'right' },
];

const selected = ref<readonly number[]>([]);
const chosen = computed(() => {
  const ids = new Set(selected.value);
  return (payees.value ?? []).filter((payee) => ids.has(payee.id));
});

/** The payee a dialog is about; `null` in the form means a new one. */
const subject = shallowRef<Payee | null>(null);
const formOpen = ref(false);
const mergeOpen = ref(false);
const deleteOpen = ref(false);
const deleteQuestion = ref('');

function openForm(payee: Payee | null): void {
  subject.value = payee;
  formOpen.value = true;
}

function askToDelete(payee: Payee, key: 'delete_confirm' | 'delete_last_identity_confirm'): void {
  subject.value = payee;
  deleteQuestion.value = t(`payees.${key}`, { name: payee.name });
  deleteOpen.value = true;
}

async function remove(): Promise<void> {
  if (subject.value === null) return;
  const { response } = await api.DELETE('/api/v1/payees/{payee_id}', {
    params: { path: { payee_id: subject.value.id } },
  });
  if (response.ok) Notify.create({ type: 'positive', message: t('payees.deleted') });
  // Also after a refusal: the payee may be gone already.
  await reloadAll();
}

async function afterMerge(): Promise<void> {
  selected.value = [];
  await reloadAll();
}
</script>

<template>
  <page-title :title="t('payees.title')">
    <q-btn color="primary" icon="person_add" :label="t('payees.add')" @click="openForm(null)" />
  </page-title>
  <load-failed v-if="payees === null && failed" @retry="reloadAll" />
  <template v-else-if="payees !== null && ready">
    <merge-suggestions v-if="groups?.length" :groups="groups" @changed="afterMerge" />
    <div v-if="chosen.length >= 2" class="k-selection-bar payees-selection">
      <div class="spa-grow">{{ t('payees.selected_count', { count: chosen.length }) }}</div>
      <q-btn
        dense
        color="primary"
        icon="merge"
        :label="t('payees.merge')"
        @click="mergeOpen = true"
      />
    </div>
    <empty-list
      v-if="payees.length === 0"
      icon="person_off"
      :title="t('payees.no_payees')"
      :hint="t('payees.no_payees_hint')"
    />
    <data-table v-else v-model:selected="selected" :rows="payees" :columns="columns">
      <template #row="{ row, selected: isSelected, open, select, toggle }">
        <payee-row
          :payee="row"
          :selected="isSelected"
          :open="open"
          @select="select"
          @toggle="toggle"
          @edit="openForm(row)"
          @delete="askToDelete(row, 'delete_confirm')"
          @delete-with-last-identity="askToDelete(row, 'delete_last_identity_confirm')"
          @changed="reload"
        />
      </template>
    </data-table>
  </template>
  <payee-form v-model="formOpen" :payee="subject" @changed="reloadAll" />
  <merge-dialog v-model="mergeOpen" :payees="chosen" @merged="afterMerge" @changed="reloadAll" />
  <confirm-dialog v-model="deleteOpen" wide :question="deleteQuestion" @confirm="remove" />
</template>

<style scoped>
.payees-selection {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 4px;
  border-radius: 4px;
  font-size: 14px;
  line-height: 20px;
}
</style>
