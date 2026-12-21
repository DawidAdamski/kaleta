<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { t } from '../../i18n';
import { typeLabel, type Account, type AccountGroup, type Institution } from './accountGroups';
import AccountRow from './AccountRow.vue';

const props = defineProps<{
  group: AccountGroup;
  byType: boolean;
  institutions: ReadonlyMap<number, Institution>;
}>();
defineEmits<{ edit: [account: Account]; delete: [account: Account] }>();
const open = defineModel<boolean>({ required: true });

function institutionOf(account: Account): Institution | undefined {
  return props.institutions.get(account.institution_id ?? 0);
}

function detailOf(account: Account): string {
  return props.byType ? (institutionOf(account)?.name ?? '—') : typeLabel(account.type);
}
</script>

<template>
  <q-expansion-item
    v-model="open"
    class="account-group k-surface"
    :icon="group.icon"
    :label="group.label"
  >
    <div role="table" class="account-table" :aria-label="group.label">
      <div role="row" class="account-row account-head spa-text-small spa-strong k-muted">
        <div role="columnheader">{{ t('common.name') }}</div>
        <div role="columnheader">{{ byType ? t('common.institution') : t('common.type') }}</div>
        <div role="columnheader" class="account-balance">{{ t('common.balance') }}</div>
        <div role="columnheader">{{ t('accounts.last_activity') }}</div>
        <div role="columnheader" :aria-label="t('common.actions')" />
      </div>
      <account-row
        v-for="account in group.accounts"
        :key="account.id"
        :account="account"
        :institution="institutionOf(account)"
        :detail="detailOf(account)"
        @edit="$emit('edit', account)"
        @delete="$emit('delete', account)"
      />
    </div>
  </q-expansion-item>
</template>

<style scoped>
.account-group {
  margin-bottom: 8px;
  padding: 20px;
  border-radius: 12px;
}
.account-table {
  padding: 16px;
}
/* Here and not in the row, for the headings too. */
.account-table :deep(.account-row) {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 176px 144px 144px 80px;
  align-items: center;
  gap: 16px;
  padding: 8px 16px;
  border-bottom: 1px solid;
}
.account-table .account-head {
  padding: 4px 16px;
}
.account-table :deep(.account-balance) {
  padding-right: 8px;
  text-align: right;
}
.body--dark .account-table :deep(.account-row) {
  border-color: var(--k-border);
}
/* Five columns do not fit on a phone: the name gets a line of its own. */
@media (max-width: 767px) {
  .account-group {
    padding: 12px 4px;
  }
  .account-table {
    padding: 4px 0;
  }
  .account-table .account-head {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }
  .account-table :deep(.account-line) {
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 4px 12px;
    margin-top: 8px;
  }
  .account-table :deep(.account-name) {
    grid-column: 1 / -1;
  }
  .account-table :deep(.account-balance) {
    padding-right: 0;
  }
}
</style>
