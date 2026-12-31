<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Settings → Import: the saved import rules, which remember a file's account and columns. */
import { Notify, type QTableColumn } from 'quasar';
import { ref, shallowRef } from 'vue';
import { api } from '../../../api/client';
import { useList } from '../../../api/list';
import ConfirmDialog from '../../../components/ConfirmDialog.vue';
import DataTable from '../../../components/DataTable.vue';
import LoadFailed from '../../../components/LoadFailed.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import ImportRuleForm from './ImportRuleForm.vue';
import ImportRuleRow from './ImportRuleRow.vue';

type Rule = components['schemas']['ImportRuleResponse'];

const { items: rules, failed, reload } = useList(() => api.GET('/api/v1/import-rules/'));
const { items: accounts, reload: reloadAccounts } = useList(() => api.GET('/api/v1/accounts/'));

const columns: QTableColumn<Rule>[] = [
  {
    name: 'pattern',
    label: t('import.filename_pattern'),
    field: 'filename_pattern',
    align: 'left',
  },
  { name: 'account', label: t('common.account'), field: 'account_name', align: 'left' },
  { name: 'mapping', label: t('settings.import_rule_mapping'), field: 'id', align: 'left' },
  {
    name: 'last_used',
    label: t('settings.import_rule_last_used'),
    field: 'last_used_at',
    align: 'left',
  },
  { name: 'active', label: t('settings.import_rule_active'), field: 'is_active', align: 'left' },
  { name: 'actions', label: '', field: 'id', align: 'right', sortable: false },
];

const chosen = shallowRef<Rule | null>(null);
const formOpen = ref(false);
const deleteOpen = ref(false);

function edit(rule: Rule): void {
  chosen.value = rule;
  formOpen.value = true;
  if (accounts.value === null) void reloadAccounts();
}

async function toggle(rule: Rule): Promise<void> {
  const active = !rule.is_active;
  const { response } = await api.PUT('/api/v1/import-rules/{rule_id}', {
    params: { path: { rule_id: rule.id } },
    body: { is_active: active },
  });
  if (response.ok) {
    Notify.create({
      type: 'positive',
      message: t('settings.import_rule_toggled', {
        state: active ? t('common.yes') : t('common.no'),
      }),
    });
  }
  await reload();
}

/** After a save: the account picked may be gone, so the accounts are read again too. */
async function reloadAll(): Promise<void> {
  await Promise.all([reload(), reloadAccounts()]);
}

function askToDelete(rule: Rule): void {
  chosen.value = rule;
  deleteOpen.value = true;
}

async function remove(): Promise<void> {
  if (chosen.value === null) return;
  const { response } = await api.DELETE('/api/v1/import-rules/{rule_id}', {
    params: { path: { rule_id: chosen.value.id } },
  });
  if (response.ok) Notify.create({ type: 'positive', message: t('settings.import_rule_deleted') });
  // Also after a refusal: the rule may be gone already.
  await reload();
}
</script>

<template>
  <section class="k-surface settings-card" data-settings-panel="import">
    <h3 class="spa-text-heading k-heading">{{ t('settings.import_rules_title') }}</h3>
    <div class="spa-text-small k-muted">{{ t('settings.import_rules_hint') }}</div>
    <data-table v-if="rules !== null && rules.length > 0" :rows="rules" :columns="columns">
      <template #row="{ row }">
        <import-rule-row
          :rule="row"
          @edit="edit(row)"
          @toggle="toggle(row)"
          @delete="askToDelete(row)"
        />
      </template>
    </data-table>
    <div v-else-if="rules !== null" class="spa-text-body k-muted">
      {{ t('settings.import_rules_empty') }}
    </div>
    <load-failed v-else-if="failed" @retry="reload" />
  </section>
  <import-rule-form
    v-model="formOpen"
    :rule="chosen"
    :accounts="accounts ?? []"
    @changed="reloadAll"
  />
  <confirm-dialog
    v-model="deleteOpen"
    :question="
      t('settings.import_rule_delete_confirm', { pattern: chosen?.filename_pattern ?? '' })
    "
    @confirm="remove"
  />
</template>

<style scoped>
.settings-card {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 20px;
  border-radius: 12px;
}
</style>
