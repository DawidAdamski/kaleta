<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Builds the tree from templates: tick some, see what they would add, add it.
 *
 * Which names are missing and how many is the API's answer. What is ticked stays until it
 * is applied, so that a look at the preview costs nothing.
 */
import { Notify } from 'quasar';
import { reactive, ref, shallowRef } from 'vue';
import { api } from '../../api/client';
import FormDialog from '../../components/FormDialog.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';

type Template = components['schemas']['CategoryTemplateResponse'];

const emit = defineEmits<{ changed: [] }>();
const templates = shallowRef<readonly Template[]>([]);
const preview = shallowRef<components['schemas']['TemplatePreviewResult'] | null>(null);
const picking = ref(false);
const previewing = ref(false);
const picked = ref<string[]>([]);
const copyNames = reactive<Record<string, string>>({});

async function start(): Promise<void> {
  const { data } = await api.GET('/api/v1/category-templates/');
  if (data === undefined) return;
  templates.value = data;
  picking.value = true;
}
defineExpose({ start });

function selection() {
  const selections = templates.value
    .filter(({ key }) => picked.value.includes(key))
    .map(({ key }) => ({ key, copy_name: copyNames[key] ?? null }));
  return { body: { selections } };
}

async function look(): Promise<boolean> {
  const { data } = await api.POST('/api/v1/category-templates/preview', selection());
  if (data === undefined) return false;
  preview.value = data;
  previewing.value = true;
  return true;
}

async function apply(): Promise<boolean> {
  const { data } = await api.POST('/api/v1/category-templates/apply', selection());
  if (data === undefined) return false;
  Notify.create({
    type: 'positive',
    message: t('categories.template_applied', { count: data.created }),
  });
  picked.value = [];
  for (const key of Object.keys(copyNames)) Reflect.deleteProperty(copyNames, key);
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="picking"
    :title="t('categories.template_picker_title')"
    :width="460"
    :save="look"
    :action="{ label: t('categories.template_preview_button') }"
  >
    <div class="spa-text-small k-muted">{{ t('categories.template_picker_hint') }}</div>
    <div class="template-list">
      <q-card v-for="template in templates" :key="template.key" class="template-card">
        <q-checkbox
          v-model="picked"
          :val="template.key"
          :label="template.name"
          class="spa-strong"
        />
        <div class="template-more spa-text-small k-muted">{{ template.description }}</div>
        <q-input
          v-if="template.repeatable"
          v-model="copyNames[template.key]"
          dense
          outlined
          class="template-more template-copy"
          :placeholder="t('categories.template_copy_name')"
          :aria-label="`${template.name}: ${t('categories.template_copy_name')}`"
        />
      </q-card>
    </div>
  </form-dialog>
  <form-dialog
    v-model="previewing"
    :title="t('categories.template_preview_title')"
    :width="460"
    :save="apply"
    :action="{ label: t('categories.template_apply'), disable: preview?.to_add === 0 }"
  >
    <div class="spa-text-body">
      {{
        preview?.to_add === 0
          ? t('categories.template_nothing_to_add')
          : t('categories.template_will_add', { count: preview?.to_add ?? 0 })
      }}
    </div>
    <ul class="preview-list" tabindex="0">
      <li
        v-for="(row, index) in preview?.rows"
        :key="index"
        class="preview-row spa-text-body"
        :class="{ 'k-muted': row.exists }"
      >
        <q-icon
          :name="row.type === 'income' ? 'trending_up' : 'trending_down'"
          :color="row.type === 'income' ? 'green' : 'red'"
          size="14px"
        />
        <span class="preview-name">{{ row.label }}</span>
        <q-icon
          v-if="row.exists"
          name="check"
          size="14px"
          role="img"
          :aria-label="t('categories.template_exists')"
        />
      </li>
    </ul>
  </form-dialog>
</template>

<style scoped>
.template-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: 384px;
  overflow: auto;
}
.template-card {
  display: flex;
  flex-shrink: 0;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
  padding: 12px;
  border: 1px solid;
}
.template-more {
  margin-left: 32px;
}
.template-copy {
  width: 224px;
  max-width: calc(100% - 32px);
}
.preview-list {
  max-height: 320px;
  margin: 0;
  padding: 0;
  overflow: auto;
  list-style: none;
}
.preview-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 0;
}
.preview-name {
  min-width: 0;
  overflow-wrap: anywhere;
}
</style>
