<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** One plan in the table: what it does, how often, when next, and its four buttons. */
import IconButton from '../../components/IconButton.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { amountTone, kindColor, repeats, signedListText } from './plannedText';

defineProps<{ plan: components['schemas']['PlannedTransactionListItem'] }>();
defineEmits<{ toggle: []; post: []; edit: []; delete: [] }>();
</script>

<template>
  <q-tr>
    <q-td class="text-left">{{ plan.name }}</q-td>
    <q-td class="text-left">{{ plan.account_name }}</q-td>
    <q-td class="text-left">{{ plan.target_account_name ?? '—' }}</q-td>
    <q-td class="text-left">{{ plan.category_name ?? '—' }}</q-td>
    <q-td class="text-left">
      <q-badge outline :color="kindColor(plan.type)">{{ t(`common.${plan.type}`) }}</q-badge>
    </q-td>
    <q-td class="text-right">
      <span class="k-amount" :class="amountTone(plan.type)">
        {{ signedListText(plan.signed_amount) }}
      </span>
    </q-td>
    <q-td class="text-left">{{ repeats(plan.frequency, plan.interval) }}</q-td>
    <q-td class="text-left">{{ plan.next_occurrence ?? '—' }}</q-td>
    <q-td class="text-left">{{ plan.end_date ?? '—' }}</q-td>
    <q-td class="text-center">
      <q-icon
        :name="plan.is_active ? 'check_circle' : 'pause_circle'"
        :color="plan.is_active ? 'positive' : 'grey-5'"
        size="1.2rem"
      />
    </q-td>
    <q-td auto-width class="text-right">
      <icon-button
        icon="power_settings_new"
        size="sm"
        :color="plan.is_active ? 'grey-6' : 'positive'"
        :name="t('planned.toggle_active')"
        :tooltip="false"
        @click="$emit('toggle')"
      />
      <icon-button
        icon="publish"
        size="sm"
        color="primary"
        :name="t('planned.post')"
        :tooltip="false"
        @click="$emit('post')"
      />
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
