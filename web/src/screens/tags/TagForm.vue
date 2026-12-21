<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Adds a tag, or edits the one it is given. What may be saved is the API's to say. */
import { Notify } from 'quasar';
import { reactive, ref } from 'vue';
import { api } from '../../api/client';
import ColorField from '../../components/ColorField.vue';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import IconButton from '../../components/IconButton.vue';
import IconPicker from '../../components/IconPicker.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';

/** What the form starts with where the tag has nothing. */
const DEFAULT_COLOR = '#42A5F5';
const DEFAULT_ICON = 'label';

const props = defineProps<{ tag: components['schemas']['TagResponse'] | null }>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });
const picking = ref(false);
const form = reactive({ name: '', icon: '', color: '', description: '' });
const { clear, errorProps } = useFieldErrors(['name', 'icon', 'color', 'description'], open);

function reset(): void {
  clear();
  form.name = props.tag?.name ?? '';
  form.icon = props.tag?.icon ?? DEFAULT_ICON;
  form.color = props.tag?.color ?? DEFAULT_COLOR;
  form.description = props.tag?.description ?? '';
}

function send() {
  const body = { ...form };
  return props.tag === null
    ? api.POST('/api/v1/tags/', { body })
    : api.PUT('/api/v1/tags/{tag_id}', { params: { path: { tag_id: props.tag.id } }, body });
}

async function save(): Promise<boolean> {
  clear();
  const message = props.tag === null ? t('tags.created') : t('tags.updated');
  const { response } = await send();
  // 404: the tag was deleted meanwhile, so there is nothing left to edit.
  if (!response.ok && response.status !== 404) return false;
  if (response.ok) Notify.create({ type: 'positive', message });
  emit('changed');
  return true;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="tag === null ? t('tags.add') : t('tags.edit')"
    :save="save"
    @reset="reset"
  >
    <q-input v-model="form.name" :label="t('tags.name')" v-bind="errorProps('name')" />
    <div class="tag-icon-row">
      <q-input
        v-model="form.icon"
        class="spa-grow"
        :label="t('tags.icon_name')"
        v-bind="errorProps('icon')"
      />
      <icon-button
        icon="grid_view"
        :name="t('tags.pick_icon')"
        color="primary"
        @click="picking = true"
      />
    </div>
    <div class="tag-preview">
      <q-icon
        :name="form.icon.trim() || DEFAULT_ICON"
        size="2rem"
        :style="{ color: form.color.trim() || DEFAULT_COLOR }"
      />
      <span class="k-muted">{{ t('tags.preview') }}</span>
    </div>
    <color-field v-model="form.color" :label="t('tags.color')" v-bind="errorProps('color')" />
    <q-input
      v-model="form.description"
      type="textarea"
      autogrow
      :label="t('tags.description')"
      :placeholder="t('tags.description_hint')"
      v-bind="errorProps('description')"
    />
  </form-dialog>
  <icon-picker v-model="picking" @pick="(icon) => (form.icon = icon)" />
</template>

<style scoped>
.tag-icon-row {
  display: flex;
  align-items: center;
  gap: 8px;
}
.tag-preview {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 4px 0;
  font-size: 14px;
  line-height: 20px;
}
</style>
