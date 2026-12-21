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
import TagCard from './TagCard.vue';
import TagForm from './TagForm.vue';

type Tag = components['schemas']['TagResponse'];

const { items: tags, failed, reload } = useList(() => api.GET('/api/v1/tags/'));
/** The tag a dialog is about; `null` in the form means a new one. */
const chosen = shallowRef<Tag | null>(null);
const formOpen = ref(false);
const deleteOpen = ref(false);

function openForm(tag: Tag | null): void {
  chosen.value = tag;
  formOpen.value = true;
}

function askToDelete(tag: Tag): void {
  chosen.value = tag;
  deleteOpen.value = true;
}

async function remove(): Promise<void> {
  if (chosen.value === null) return;
  const { response } = await api.DELETE('/api/v1/tags/{tag_id}', {
    params: { path: { tag_id: chosen.value.id } },
  });
  if (response.ok) Notify.create({ type: 'positive', message: t('tags.deleted') });
  // Also after a refusal: the tag may be gone already.
  await reload();
}
</script>

<template>
  <page-title plain :title="t('tags.title')">
    <q-btn color="primary" icon="add" :label="t('tags.add')" @click="openForm(null)" />
  </page-title>
  <div v-if="tags !== null && tags.length > 0" class="tags-grid">
    <tag-card
      v-for="tag in tags"
      :key="tag.id"
      :tag="tag"
      @edit="openForm(tag)"
      @delete="askToDelete(tag)"
    />
  </div>
  <empty-list
    v-else-if="tags !== null"
    icon="label_off"
    :title="t('tags.no_tags')"
    :hint="t('tags.no_tags_hint')"
  />
  <load-failed v-else-if="failed" @retry="reload" />
  <tag-form v-model="formOpen" :tag="chosen" @changed="reload" />
  <confirm-dialog
    v-model="deleteOpen"
    :question="t('tags.delete_confirm', { name: chosen?.name ?? '' })"
    @confirm="remove"
  />
</template>

<style scoped>
.tags-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 16px;
}
</style>
