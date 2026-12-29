<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Adds a physical asset, or edits the one it is given and deletes it from here:
 * artboard `3b` gives each row one pencil, so the delete is a step inside it.
 * What may be saved is the API's to say.
 */
import { Notify } from 'quasar';
import { computed, reactive, ref } from 'vue';
import { api } from '../../api/client';
import AmountField from '../../components/AmountField.vue';
import ConfirmDialog from '../../components/ConfirmDialog.vue';
import { useFieldErrors } from '../../components/fieldErrors';
import FormDialog from '../../components/FormDialog.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { sameAmount } from '../../money';
import { ASSET_TYPES } from './netWorthText';

type Asset = components['schemas']['NetWorthPhysicalAsset'];
type AssetType = Asset['type'];

const props = defineProps<{ asset: Asset | null; currency: string }>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });
const asking = ref(false);
const form = reactive({ name: '', type: 'other' as AssetType, value: '0.00', description: '' });
const { clear, errorProps } = useFieldErrors(['name', 'type', 'value', 'description'], open);

const typeOptions = computed(() =>
  (Object.keys(ASSET_TYPES) as AssetType[]).map((value) => ({
    value,
    label: t(ASSET_TYPES[value]),
  })),
);

function reset(): void {
  clear();
  form.name = props.asset?.name ?? '';
  form.type = props.asset?.type ?? 'other';
  form.value = props.asset?.value ?? '0.00';
  form.description = props.asset?.description ?? '';
}

function send() {
  const { asset } = props;
  if (asset === null) return api.POST('/api/v1/assets/', { body: { ...form } });
  // The value goes only when it was changed, so that nothing typed is lost to rounding.
  const body = { name: form.name, type: form.type, description: form.description };
  return api.PATCH('/api/v1/assets/{asset_id}', {
    params: { path: { asset_id: asset.id } },
    body: sameAmount(form.value, asset.value) ? body : { ...body, value: form.value },
  });
}

async function save(): Promise<boolean> {
  clear();
  const message = props.asset === null ? t('net_worth.asset_added') : t('net_worth.asset_saved');
  const { response } = await send();
  // 404: the asset was deleted meanwhile, so there is nothing left to edit.
  if (!response.ok && response.status !== 404) return false;
  if (response.ok) Notify.create({ type: 'positive', message });
  emit('changed');
  return true;
}

async function remove(): Promise<void> {
  const { asset } = props;
  if (asset === null) return;
  const { response } = await api.DELETE('/api/v1/assets/{asset_id}', {
    params: { path: { asset_id: asset.id } },
  });
  open.value = false;
  if (response.ok) Notify.create({ type: 'positive', message: t('net_worth.asset_deleted') });
  emit('changed');
}
</script>

<template>
  <form-dialog
    v-model="open"
    :title="asset === null ? t('net_worth.add_asset_title') : t('net_worth.edit_asset')"
    :save="save"
    @reset="reset"
  >
    <q-input v-model="form.name" :label="t('net_worth.asset_name')" v-bind="errorProps('name')" />
    <q-select
      v-model="form.type"
      :options="typeOptions"
      emit-value
      map-options
      :label="t('net_worth.asset_type')"
      v-bind="errorProps('type')"
    />
    <amount-field
      v-model="form.value"
      :label="t('net_worth.asset_value', { currency })"
      v-bind="errorProps('value')"
    />
    <q-input
      v-model="form.description"
      :label="t('net_worth.asset_note')"
      v-bind="errorProps('description')"
    />
    <template v-if="asset !== null" #actions>
      <q-btn
        flat
        color="negative"
        icon="delete"
        :label="t('common.delete')"
        @click="asking = true"
      />
    </template>
  </form-dialog>
  <confirm-dialog
    v-if="asset !== null"
    v-model="asking"
    :question="t('net_worth.delete_asset_confirm', { name: asset.name })"
    @confirm="remove"
  >
    <div class="k-muted spa-text-small">{{ t('net_worth.cannot_undo') }}</div>
  </confirm-dialog>
</template>
