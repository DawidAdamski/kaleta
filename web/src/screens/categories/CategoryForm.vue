<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Adds a category, or edits the one it is given. What may be saved is the API's to say. */
import { Notify } from 'quasar';
import { computed, reactive } from 'vue';
import { api } from '../../api/client';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import { t } from '../../i18n';
import type { Category, CategoryType } from './tree';

const props = defineProps<{
  /** `null` adds a new one, of `type` and under `parent`. */
  category: Category | null;
  type: CategoryType;
  parent: Category | null;
  roots: readonly Category[];
}>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });
const form = reactive({
  name: '',
  type: 'expense' as CategoryType,
  parent_id: null as number | null,
});
const { clear, errorProps } = useFieldErrors(['name', 'type', 'parent_id'], open);

/** The root of the subscriptions stays an expense category at the top: the API refuses more. */
const anchored = computed(() => props.category?.is_subscriptions_root === true);
const types = computed(() =>
  [
    { value: 'expense', label: t('common.expense') },
    { value: 'income', label: t('common.income') },
  ].filter(({ value }) => !anchored.value || value === 'expense' || value === props.type),
);
/** The parent it starts with is among them, also where a new category could not go. */
const parents = computed(() => {
  const roots = anchored.value
    ? []
    : props.roots.filter((c) => c.type === form.type && c.id !== props.category?.id);
  const { parent } = props;
  const missing =
    parent !== null && form.type === props.type && !roots.some((c) => c.id === parent.id);
  return [
    { value: null, label: t('categories.none_parent') },
    ...[...roots, ...(missing ? [parent] : [])].map(({ id, name }) => ({ value: id, label: name })),
  ];
});

function reset(): void {
  clear();
  form.name = props.category?.name ?? '';
  form.type = props.type;
  form.parent_id = props.parent?.id ?? null;
}

/** The other type has other parents. Back at the first one, so is the parent. */
function changeType(type: CategoryType): void {
  form.type = type;
  form.parent_id = type === props.type ? (props.parent?.id ?? null) : null;
}

function send() {
  const body = { ...form };
  return props.category === null
    ? api.POST('/api/v1/categories/', { body })
    : api.PUT('/api/v1/categories/{category_id}', {
        params: { path: { category_id: props.category.id } },
        body,
      });
}

async function save(): Promise<boolean> {
  clear();
  const message = props.category === null ? t('categories.created') : t('categories.updated');
  const { response } = await send();
  // 404 is the parent, and then its field says so, or the category itself: nothing to edit.
  const gone = response.status === 404 && errorProps('parent_id').error === null;
  if (!response.ok && !gone) return false;
  if (response.ok) Notify.create({ type: 'positive', message });
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="category === null ? t('categories.add') : t('categories.edit')"
    :width="384"
    :save="save"
    @reset="reset"
  >
    <q-input v-model="form.name" :label="`${t('common.name')} *`" v-bind="errorProps('name')" />
    <q-select
      :model-value="form.type"
      :options="types"
      :disable="types.length === 1"
      emit-value
      map-options
      :label="t('common.type')"
      v-bind="errorProps('type')"
      @update:model-value="changeType"
    />
    <q-select
      v-model="form.parent_id"
      :options="parents"
      :disable="anchored && parents.length === 1"
      emit-value
      map-options
      :label="t('categories.parent')"
      v-bind="errorProps('parent_id')"
    />
  </form-dialog>
</template>
