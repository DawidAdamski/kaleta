<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import IconButton from '../../components/IconButton.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';

defineProps<{ rule: components['schemas']['CategorisationRuleResponse'] }>();
defineEmits<{ edit: []; delete: [] }>();
</script>

<template>
  <q-tr>
    <q-td class="text-left">{{ rule.pattern }}</q-td>
    <q-td class="text-left">{{ rule.category_name ?? '—' }}</q-td>
    <q-td class="text-left">{{ t('rules.match_mode_contains') }}</q-td>
    <q-td class="text-left">{{ rule.is_active ? t('common.yes') : t('common.no') }}</q-td>
    <q-td class="text-left">{{ rule.priority }}</q-td>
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
</template>
