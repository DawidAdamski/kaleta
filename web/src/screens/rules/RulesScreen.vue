<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { Notify, type QTableColumn } from 'quasar';
import { ref, shallowRef } from 'vue';
import { api } from '../../api/client';
import { useList } from '../../api/list';
import ConfirmDialog from '../../components/ConfirmDialog.vue';
import DataTable from '../../components/DataTable.vue';
import EmptyList from '../../components/EmptyList.vue';
import LoadFailed from '../../components/LoadFailed.vue';
import PageTitle from '../../components/PageTitle.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import RuleForm from './RuleForm.vue';
import RuleRow from './RuleRow.vue';

type Rule = components['schemas']['CategorisationRuleResponse'];

/** In the order the API gives them, which is the order an import tries them in. */
const { items: rules, failed, reload } = useList(() => api.GET('/api/v1/categorisation-rules/'));
const { items: categories, reload: reloadCategories } = useList(() =>
  api.GET('/api/v1/categories/options'),
);

const columns: QTableColumn<Rule>[] = [
  { name: 'pattern', label: t('rules.pattern'), field: 'pattern', align: 'left' },
  { name: 'category', label: t('common.category'), field: 'category_name', align: 'left' },
  { name: 'match', label: t('rules.match_mode'), field: 'match_mode', align: 'left' },
  { name: 'active', label: t('rules.active'), field: 'is_active', align: 'left' },
  { name: 'priority', label: t('rules.priority'), field: 'priority', align: 'left' },
  { name: 'actions', label: '', field: 'id', align: 'right' },
];

/** The rule a dialog is about; `null` in the form means a new one. */
const chosen = shallowRef<Rule | null>(null);
const formOpen = ref(false);
const deleteOpen = ref(false);

function openForm(rule: Rule | null): void {
  chosen.value = rule;
  formOpen.value = true;
  // Not read yet, or it failed: without them no category can be picked.
  if (categories.value === null) void reloadCategories();
}

function askToDelete(rule: Rule): void {
  chosen.value = rule;
  deleteOpen.value = true;
}

async function reloadAll(): Promise<void> {
  await Promise.all([reload(), reloadCategories()]);
}

async function remove(): Promise<void> {
  if (chosen.value === null) return;
  const { response } = await api.DELETE('/api/v1/categorisation-rules/{rule_id}', {
    params: { path: { rule_id: chosen.value.id } },
  });
  if (response.ok) Notify.create({ type: 'positive', message: t('rules.deleted') });
  // Also after a refusal: the rule may be gone already.
  await reload();
}
</script>

<template>
  <page-title :title="t('rules.title')" :subtitle="t('rules.subtitle')">
    <q-btn color="primary" icon="add" :label="t('rules.add')" @click="openForm(null)" />
  </page-title>
  <data-table v-if="rules !== null && rules.length > 0" :rows="rules" :columns="columns">
    <template #row="{ row }">
      <rule-row :rule="row" @edit="openForm(row)" @delete="askToDelete(row)" />
    </template>
  </data-table>
  <empty-list
    v-else-if="rules !== null"
    icon="rule"
    :title="t('rules.no_rules')"
    :hint="t('rules.no_rules_hint')"
  />
  <load-failed v-else-if="failed" @retry="reloadAll" />
  <rule-form
    v-model="formOpen"
    :rule="chosen"
    :categories="categories ?? []"
    @changed="reloadAll"
  />
  <confirm-dialog
    v-model="deleteOpen"
    :question="
      t('rules.delete_confirm', {
        pattern: chosen?.pattern ?? '',
        category: chosen?.category_name ?? '',
      })
    "
    @confirm="remove"
  />
</template>
