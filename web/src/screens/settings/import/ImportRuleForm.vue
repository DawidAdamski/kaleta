<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Edits a saved import rule: its pattern, its account, whether it is on. */
import { Notify } from 'quasar';
import { computed, reactive } from 'vue';
import { api } from '../../../api/client';
import { useFieldErrors } from '../../../components/fieldErrors';
import FormDialog from '../../../components/FormDialog.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';

const props = defineProps<{
  rule: components['schemas']['ImportRuleResponse'] | null;
  accounts: readonly components['schemas']['AccountResponse'][];
}>();
const emit = defineEmits<{ changed: [] }>();
const open = defineModel<boolean>({ required: true });
const form = reactive({ pattern: '', account: null as number | null, active: true });
const { clear, errorProps } = useFieldErrors(['filename_pattern', 'account_id'], open);

const accountOptions = computed(() =>
  props.accounts.map((account) => ({
    label: `${account.name} (${account.currency})`,
    value: account.id,
  })),
);

function reset(): void {
  clear();
  form.pattern = props.rule?.filename_pattern ?? '';
  form.account = props.rule?.account_id ?? null;
  form.active = props.rule?.is_active ?? true;
}

async function save(): Promise<boolean> {
  clear();
  if (props.rule === null) return true;
  const { response } = await api.PUT('/api/v1/import-rules/{rule_id}', {
    params: { path: { rule_id: props.rule.id } },
    // No account picked is 0: the API answers that it does not exist.
    body: { filename_pattern: form.pattern, account_id: form.account ?? 0, is_active: form.active },
  });
  if (response.ok) Notify.create({ type: 'positive', message: t('settings.import_rule_updated') });
  else if (response.status !== 404) return false;
  // 404: the rule is gone, or the account; the lists are old then. A gone account
  // stands at its field and the dialog stays open, with what was typed, for another pick.
  emit('changed');
  return errorProps('account_id').error === null;
}
</script>

<template>
  <form-dialog
    v-model="open"
    :width="480"
    :title="t('settings.import_rule_edit')"
    :save="save"
    @reset="reset"
  >
    <q-input
      v-model="form.pattern"
      :label="t('import.filename_pattern')"
      v-bind="errorProps('filename_pattern')"
    />
    <q-select
      v-model="form.account"
      emit-value
      map-options
      :options="accountOptions"
      :label="t('import.target_account')"
      v-bind="errorProps('account_id')"
    />
    <q-toggle v-model="form.active" class="rule-active" :label="t('settings.import_rule_active')" />
  </form-dialog>
</template>

<style scoped>
.rule-active {
  align-self: flex-start;
}
</style>
