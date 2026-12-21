<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { Notify } from 'quasar';
import { ref, shallowRef } from 'vue';
import { api } from '../../api/client';
import { useList } from '../../api/list';
import ConfirmDialog from '../../components/ConfirmDialog.vue';
import EmptyList from '../../components/EmptyList.vue';
import LoadFailed from '../../components/LoadFailed.vue';
import PageTitle from '../../components/PageTitle.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import InstitutionCard from './InstitutionCard.vue';
import InstitutionForm from './InstitutionForm.vue';

type Institution = components['schemas']['InstitutionResponse'];

const { items: institutions, failed, reload } = useList(() => api.GET('/api/v1/institutions/'));
/** The institution a dialog is about; `null` in the form means a new one. */
const chosen = shallowRef<Institution | null>(null);
const formOpen = ref(false);
const deleteOpen = ref(false);

function openForm(institution: Institution | null): void {
  chosen.value = institution;
  formOpen.value = true;
}

function askToDelete(institution: Institution): void {
  chosen.value = institution;
  deleteOpen.value = true;
}

async function remove(): Promise<void> {
  if (chosen.value === null) return;
  const { response } = await api.DELETE('/api/v1/institutions/{institution_id}', {
    params: { path: { institution_id: chosen.value.id } },
  });
  if (response.ok) Notify.create({ type: 'positive', message: t('institutions.deleted') });
  // Also after a refusal: the institution may be gone already.
  await reload();
}
</script>

<template>
  <page-title :title="t('institutions.title')">
    <q-btn color="primary" icon="add" :label="t('institutions.add')" @click="openForm(null)" />
  </page-title>
  <div v-if="institutions !== null && institutions.length > 0" class="institutions-grid">
    <institution-card
      v-for="institution in institutions"
      :key="institution.id"
      :institution="institution"
      @edit="openForm(institution)"
      @delete="askToDelete(institution)"
    />
  </div>
  <empty-list
    v-else-if="institutions !== null"
    icon="account_balance"
    :title="t('institutions.no_institutions')"
    :hint="t('institutions.no_institutions_hint')"
  />
  <load-failed v-else-if="failed" @retry="reload" />
  <institution-form v-model="formOpen" :institution="chosen" @changed="reload" />
  <confirm-dialog
    v-model="deleteOpen"
    :question="t('institutions.delete_confirm', { name: chosen?.name ?? '' })"
    @confirm="remove"
  />
</template>

<style scoped>
.institutions-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 16px;
}
</style>
