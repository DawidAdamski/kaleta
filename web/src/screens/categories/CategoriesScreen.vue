<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { Notify } from 'quasar';
import { computed, ref, shallowRef, useTemplateRef } from 'vue';
import { api } from '../../api/client';
import { useList } from '../../api/list';
import ConfirmDialog from '../../components/ConfirmDialog.vue';
import LoadFailed from '../../components/LoadFailed.vue';
import PageTitle from '../../components/PageTitle.vue';
import { t } from '../../i18n';
import CategoryForm from './CategoryForm.vue';
import CategoryGroup from './CategoryGroup.vue';
import TemplatePicker from './TemplatePicker.vue';
import type { Category, CategoryType, Place } from './tree';

interface Subject {
  readonly category: Category | null;
  readonly type: CategoryType;
  readonly parent: Category | null;
}

const { items: roots, failed, reload } = useList(() => api.GET('/api/v1/categories/tree'));
const groups = computed(() =>
  (['income', 'expense'] as const).map((type) => ({
    type,
    roots: (roots.value ?? []).filter((root) => root.type === type),
  })),
);

/** What the form is about. */
const subject = shallowRef<Subject>({ category: null, type: 'expense', parent: null });
const formOpen = ref(false);
const doomed = shallowRef<Category | null>(null);
const deleteOpen = ref(false);
const picker = useTemplateRef<InstanceType<typeof TemplatePicker>>('picker');

const deleteQuestion = computed(() => {
  const question = t('categories.delete_confirm', { name: doomed.value?.name ?? '' });
  const nested = (doomed.value?.children ?? []).length > 0;
  const warning = nested ? 'delete_subcategory_warning' : 'delete_warning';
  return `${question} ${t(`categories.${warning}`)}`;
});

function openForm(about: Subject): void {
  subject.value = about;
  formOpen.value = true;
}

function add(type: CategoryType, parent: Category | null): void {
  openForm({ category: null, type, parent });
}

function edit({ category, parent }: Place): void {
  openForm({ category, type: category.type, parent });
}

function askToDelete(category: Category): void {
  doomed.value = category;
  deleteOpen.value = true;
}

async function remove(): Promise<void> {
  if (doomed.value === null) return;
  const { response } = await api.DELETE('/api/v1/categories/{category_id}', {
    params: { path: { category_id: doomed.value.id } },
  });
  if (response.ok) Notify.create({ type: 'positive', message: t('categories.deleted') });
  // Also after a refusal: the category may be gone already.
  await reload();
}
</script>

<template>
  <page-title :title="t('categories.title')">
    <div class="categories-actions">
      <q-btn
        outline
        class="k-accent-text"
        icon="library_add"
        :label="t('categories.load_template')"
        @click="picker?.start()"
      />
      <q-btn
        color="primary"
        icon="add"
        :label="t('categories.add')"
        @click="add('expense', null)"
      />
    </div>
  </page-title>
  <template v-if="roots !== null">
    <category-group
      v-for="group in groups"
      :key="group.type"
      :type="group.type"
      :roots="group.roots"
      @add="(parent) => add(group.type, parent)"
      @edit="edit"
      @delete="askToDelete"
    />
  </template>
  <load-failed v-else-if="failed" @retry="reload" />
  <category-form v-model="formOpen" v-bind="subject" :roots="roots ?? []" @changed="reload" />
  <confirm-dialog v-model="deleteOpen" wide :question="deleteQuestion" @confirm="remove" />
  <template-picker ref="picker" @changed="reload" />
</template>

<style scoped>
.categories-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
</style>
