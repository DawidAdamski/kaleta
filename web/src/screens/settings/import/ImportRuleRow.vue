<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import IconButton from '../../../components/IconButton.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { columnSummary } from './columnSummary';

defineProps<{ rule: components['schemas']['ImportRuleResponse'] }>();
defineEmits<{ edit: []; toggle: []; delete: [] }>();
</script>

<template>
  <q-tr>
    <q-td class="text-left">{{ rule.filename_pattern }}</q-td>
    <q-td class="text-left">{{ rule.account_name ?? rule.account_id }}</q-td>
    <q-td class="text-left">{{ columnSummary(rule.column_mapping) }}</q-td>
    <q-td class="text-left">{{ rule.last_used_at ? rule.last_used_at.slice(0, 10) : '—' }}</q-td>
    <q-td class="text-left">{{ rule.is_active ? t('common.yes') : t('common.no') }}</q-td>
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
        :icon="rule.is_active ? 'toggle_on' : 'toggle_off'"
        size="sm"
        color="primary"
        :name="t('settings.import_rule_toggle')"
        :tooltip="false"
        @click="$emit('toggle')"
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
</template>
