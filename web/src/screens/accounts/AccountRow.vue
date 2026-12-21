<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import IconButton from '../../components/IconButton.vue';
import InstitutionAvatar from '../../components/InstitutionAvatar.vue';
import { t } from '../../i18n';
import { moneyText } from '../../money';
import type { Account, Institution } from './accountGroups';

defineProps<{
  account: Account;
  institution: Institution | undefined;
  /** What the group does not say already: the institution, or the type. */
  detail: string;
}>();
defineEmits<{ edit: []; delete: [] }>();
</script>

<template>
  <div role="row" class="account-row account-line spa-text-body">
    <div role="cell" class="account-name">
      <institution-avatar v-if="institution" :institution="institution" small />
      <!-- The space stays, so that the names are in line. -->
      <div v-else class="account-no-avatar" />
      <span class="spa-strong">{{ account.name }}</span>
    </div>
    <div role="cell" class="account-detail k-muted">{{ detail }}</div>
    <div role="cell" class="account-balance k-mono">
      {{ moneyText(account.balance, account.currency) }}
    </div>
    <div role="cell" class="account-activity k-mono">
      {{ account.newest_transaction_date ?? '—' }}
    </div>
    <div role="cell" class="account-actions">
      <icon-button
        icon="edit"
        :name="t('common.edit')"
        :tooltip="false"
        size="sm"
        color="primary"
        @click="$emit('edit')"
      />
      <icon-button
        icon="delete"
        :name="t('common.delete')"
        :tooltip="false"
        size="sm"
        color="negative"
        @click="$emit('delete')"
      />
    </div>
  </div>
</template>

<style scoped>
.account-line {
  margin-top: 16px;
}
.account-name {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
/* Not the balance: a number that breaks in two reads as another one. */
.account-name span,
.account-detail {
  min-width: 0;
  overflow-wrap: anywhere;
}
.account-no-avatar {
  flex: none;
  width: 24px;
}
.account-actions {
  display: flex;
  justify-content: flex-end;
  gap: 4px;
}
</style>
