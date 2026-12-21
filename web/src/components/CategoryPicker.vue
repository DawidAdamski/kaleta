<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * One category out of all, found by typing a part of its name or its parent's.
 *
 * `options` is the answer of `GET /api/v1/categories/options`, read by the screen, so
 * that several pickers share it; the labels and their order are the API's. `type`
 * leaves the categories of one type. The model is the id. An id that is not in
 * `options` shows as nothing picked, and is kept.
 */
import type { QSelect } from 'quasar';
import { computed, ref, useTemplateRef } from 'vue';
import type { components } from '../generated/api';
import { t } from '../i18n';

type Option = components['schemas']['CategoryOption'];

const {
  options,
  type = undefined,
  label = undefined,
} = defineProps<{
  options: readonly Option[];
  type?: Option['type'];
  /** "Category", when the screen has no better word. */
  label?: string;
  /** Whether the choice can be taken back. */
  clearable?: boolean;
}>();
const category = defineModel<number | null>({ required: true });
const select = useTemplateRef<QSelect>('select');

const typed = ref('');
const shown = computed(() => {
  const wanted = typed.value.toLocaleLowerCase();
  return options.filter(
    (option) =>
      (type === undefined || option.type === type) &&
      option.label.toLocaleLowerCase().includes(wanted),
  );
});
const picked = computed(() => options.find((option) => option.id === category.value) ?? null);

function filter(text: string, update: (apply: () => void) => void): void {
  update(() => {
    typed.value = text;
  });
}

/** Typing replaces the category that stands in the field, instead of adding to its name. */
function selectName(): void {
  const input = (select.value?.$el as HTMLElement | undefined)?.querySelector('input');
  if (input && input.value === picked.value?.label) input.select();
}
</script>

<template>
  <q-select
    ref="select"
    :model-value="picked"
    :options="shown"
    option-value="id"
    option-label="label"
    :label="label ?? t('common.category')"
    :clearable="clearable"
    use-input
    hide-selected
    fill-input
    input-debounce="0"
    @filter="filter"
    @popup-show="selectName"
    @update:model-value="(option: Option | null) => (category = option?.id ?? null)"
  >
    <template #no-option>
      <q-item>
        <q-item-section class="k-muted">{{ t('common.no_data') }}</q-item-section>
      </q-item>
    </template>
  </q-select>
</template>
