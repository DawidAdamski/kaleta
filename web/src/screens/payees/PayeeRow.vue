<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { computed } from 'vue';
import IconButton from '../../components/IconButton.vue';
import RowToggle from '../../components/RowToggle.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import PayeeIdentities from './PayeeIdentities.vue';

const props = defineProps<{
  payee: components['schemas']['PayeeListItemResponse'];
  selected: boolean;
  open: boolean;
}>();
defineEmits<{
  select: [on: boolean];
  toggle: [];
  edit: [];
  delete: [];
  deleteWithLastIdentity: [];
  changed: [];
}>();

const NOTES_SHOWN = 80;
const notes = computed(() => {
  const all = [...(props.payee.notes ?? '')];
  return all.length > NOTES_SHOWN ? `${all.slice(0, NOTES_SHOWN).join('')}…` : all.join('');
});
</script>

<template>
  <q-tr :class="{ selected }">
    <q-td auto-width>
      <q-checkbox
        dense
        :model-value="selected"
        :aria-label="t('common.select_row', { name: payee.name })"
        @update:model-value="(on: boolean) => $emit('select', on)"
      />
    </q-td>
    <q-td class="text-left">{{ payee.name }}</q-td>
    <q-td class="text-left">
      <row-toggle
        :label="t('payees.identity_count', { count: payee.identities.length })"
        :open="open"
        data-identities-toggle
        @click="$emit('toggle')"
      />
    </q-td>
    <q-td class="text-right">{{ payee.transaction_count }}</q-td>
    <q-td class="text-left">{{ notes }}</q-td>
    <q-td auto-width class="text-right">
      <icon-button
        icon="edit"
        size="sm"
        color="primary"
        :name="t('common.edit')"
        :tooltip="false"
        @click="$emit('edit')"
      />
      <icon-button
        icon="delete"
        size="sm"
        color="negative"
        :name="t('common.delete')"
        :tooltip="false"
        @click="$emit('delete')"
      />
    </q-td>
  </q-tr>
  <payee-identities
    v-if="open"
    :payee="payee"
    @changed="$emit('changed')"
    @last="$emit('deleteWithLastIdentity')"
  />
</template>
