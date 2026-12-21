<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Adds an institution, or edits the one it is given. What may be saved is the API's to say.
 *
 * The logo is a request of its own, after the rest. When it is refused, the rest is
 * saved: the form stays open on that institution, so saving again adds no second one.
 */
import { Notify } from 'quasar';
import { computed, reactive, ref, shallowRef, watch } from 'vue';
import { api, sendFile } from '../../api/client';
import ColorField from '../../components/ColorField.vue';
import { useFieldErrors } from '../../components/fieldErrors';
import FileField from '../../components/FileField.vue';
import FormDialog from '../../components/FormDialog.vue';
import IconButton from '../../components/IconButton.vue';
import { logoUrl } from '../../components/institutionLogo';
import type { components } from '../../generated/api';
import { institutionDefaults, institutionTypes, logoFile } from '../../generated/shared';
import { t } from '../../i18n';

type Institution = components['schemas']['InstitutionResponse'];

const NEW: Pick<Institution, 'name' | 'type' | 'color' | 'website' | 'description'> = {
  name: '',
  type: institutionDefaults.type,
};

const props = defineProps<{ institution: Institution | null }>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });

/** What is on the server; `null` until a new one is saved. */
const saved = shallowRef<Institution | null>(null);
const form = reactive({
  name: '',
  type: NEW.type,
  color: '',
  website: '',
  description: '',
});
const newLogo = shallowRef<File | null>(null);
const removeLogo = ref(false);
const newLogoPicture = ref<string | null>(null);

const { clear, errorProps } = useFieldErrors(
  ['name', 'type', 'color', 'website', 'description', 'logo'],
  open,
);

const types = computed(() =>
  institutionTypes.map((type) => ({ value: type, label: t(`institutions.${type}`) })),
);
const logoPicture = computed(() => {
  if (newLogo.value !== null) return newLogoPicture.value;
  return saved.value?.has_logo && !removeLogo.value ? logoUrl(saved.value) : null;
});

// The page's policy allows `data:` pictures and no `blob:` ones.
watch(newLogo, (file) => {
  newLogoPicture.value = null;
  if (file === null) return;
  const reader = new FileReader();
  reader.onload = () => {
    if (file === newLogo.value) newLogoPicture.value = String(reader.result);
  };
  reader.readAsDataURL(file);
});

function reset(): void {
  clear();
  saved.value = props.institution;
  const start = props.institution ?? NEW;
  form.name = start.name;
  form.type = start.type;
  form.color = start.color ?? institutionDefaults.color;
  form.website = start.website ?? '';
  form.description = start.description ?? '';
  newLogo.value = null;
  removeLogo.value = false;
}

function dropLogo(): void {
  newLogo.value = null;
  removeLogo.value = true;
}

function sendForm() {
  const body = { ...form };
  return saved.value === null
    ? api.POST('/api/v1/institutions/', { body })
    : api.PUT('/api/v1/institutions/{institution_id}', {
        params: { path: { institution_id: saved.value.id } },
        body,
      });
}

/** The status of the logo's own request, or `null` when there is nothing to change. */
async function sendLogo({ id, has_logo }: Institution): Promise<number | null> {
  const params = { path: { institution_id: id } };
  const path = '/api/v1/institutions/{institution_id}/logo';
  if (newLogo.value !== null) {
    const { response } = await api.PUT(path, { params, ...sendFile(newLogo.value) });
    return response.status;
  }
  if (!removeLogo.value || !has_logo) return null;
  return (await api.DELETE(path, { params })).response.status;
}

async function save(): Promise<boolean> {
  clear();
  const message = saved.value === null ? t('institutions.created') : t('institutions.updated');
  const adding = saved.value === null;
  const { data, response } = await sendForm();
  if (data === undefined && response.status !== 404) return false;
  // 404, here and for the logo: deleted meanwhile, so there is nothing left to edit.
  let status = response.status;
  if (data !== undefined) {
    saved.value = data;
    status = (await sendLogo(data)) ?? status;
  }
  const done = status < 400;
  if (done || (adding && status !== 404)) Notify.create({ type: 'positive', message });
  emit('changed');
  return done || status === 404;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :width="480"
    :title="saved === null ? t('institutions.add') : t('institutions.edit')"
    :save="save"
    @reset="reset"
  >
    <q-input v-model="form.name" :label="`${t('common.name')} *`" v-bind="errorProps('name')" />
    <q-select
      v-model="form.type"
      emit-value
      map-options
      :options="types"
      :label="t('common.type')"
      v-bind="errorProps('type')"
    />
    <div class="institution-color">
      <div
        class="institution-swatch"
        :style="{ background: form.color.trim() || institutionDefaults.color }"
      />
      <color-field
        v-model="form.color"
        class="spa-grow"
        :label="t('institutions.color')"
        v-bind="errorProps('color')"
      />
    </div>
    <q-input
      v-model="form.website"
      :label="t('institutions.website')"
      v-bind="errorProps('website')"
    />
    <q-input
      v-model="form.description"
      type="textarea"
      rows="2"
      :label="t('common.description')"
      v-bind="errorProps('description')"
    />
    <div class="institution-logo">
      <img
        v-if="logoPicture"
        class="institution-logo-picture"
        :src="logoPicture"
        :alt="t('institutions.logo')"
      />
      <file-field
        v-model="newLogo"
        class="spa-grow"
        :label="t('institutions.upload_logo')"
        :accepts="logoFile"
        v-bind="errorProps('logo')"
      />
      <icon-button
        v-if="logoPicture"
        icon="close"
        :name="t('institutions.remove_logo')"
        color="negative"
        @click="dropLogo"
      />
    </div>
  </form-dialog>
</template>

<style scoped>
.institution-color,
.institution-logo {
  display: flex;
  align-items: center;
  gap: 8px;
}
.institution-swatch {
  flex: none;
  width: 36px;
  height: 36px;
  border: 1px solid rgb(0 0 0 / 20%);
  border-radius: 6px;
}
.institution-logo {
  padding: 8px 0;
}
.institution-logo-picture {
  flex: none;
  width: 40px;
  height: 40px;
  object-fit: contain;
  border: 1px solid rgb(0 0 0 / 10%);
  border-radius: 8px;
  background: #fff;
}
</style>
