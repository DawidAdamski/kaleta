<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Step 4: where the rows go. Each change is sent with the file again, and the answer
 * says whether the file is ready and what it still lacks.
 */
import { computed } from 'vue';
import { t } from '../../i18n';
import type { AccountOption, CategoryOption } from './options';
import type { QueuedFile, SettingsPatch } from './queue';

const props = defineProps<{
  file: QueuedFile;
  accounts: readonly AccountOption[];
  expenseCategories: readonly CategoryOption[];
  incomeCategories: readonly CategoryOption[];
}>();
const emit = defineEmits<{ change: [patch: SettingsPatch] }>();

const currencyWarning = computed(() => {
  const metadata = props.file.parse?.metadata;
  if (props.file.parse?.currency_warning !== true || !metadata) return '';
  const account = props.accounts.find((a) => a.value === props.file.accountId);
  return t('import.currency_mismatch', {
    file: metadata.currency,
    account: account?.currency ?? '',
  });
});

/** What the field shows is what Remember saves: the suggestion, else the file's own name. */
const pattern = computed(() => props.file.pattern || props.file.filename);

function setPattern(value: string | number | null): void {
  emit('change', { pattern: String(value ?? '').trim() });
}
</script>

<template>
  <q-card flat class="k-surface import-card">
    <div class="k-card-title import-settings__title">{{ t('import.settings_section') }}</div>
    <div v-if="currencyWarning" class="spa-text-body k-trend--warn">{{ currencyWarning }}</div>
    <div class="import-settings__pickers">
      <q-select
        :model-value="file.accountId"
        :options="accounts"
        :label="t('import.target_account')"
        emit-value
        map-options
        class="import-settings__account"
        @update:model-value="(value: number | null) => emit('change', { accountId: value })"
      />
      <q-select
        :model-value="file.expenseId"
        :options="expenseCategories"
        :label="t('import.default_expense_cat')"
        emit-value
        map-options
        class="import-settings__category"
        @update:model-value="(value: number | null) => emit('change', { expenseId: value })"
      />
      <q-select
        :model-value="file.incomeId"
        :options="incomeCategories"
        :label="t('import.default_income_cat')"
        emit-value
        map-options
        class="import-settings__category"
        @update:model-value="(value: number | null) => emit('change', { incomeId: value })"
      />
    </div>
    <div class="import-settings__line">
      <q-checkbox
        :model-value="file.skipDuplicates"
        :label="t('import.skip_duplicates')"
        @update:model-value="(value: boolean) => emit('change', { skipDuplicates: value })"
      />
      <q-icon name="help_outline" size="1rem" class="k-muted cursor-pointer">
        <q-tooltip>{{ t('import.skip_duplicates_help') }}</q-tooltip>
      </q-icon>
    </div>
    <div class="import-settings__remember">
      <q-checkbox
        :model-value="file.remember"
        :label="t('import.remember_mapping')"
        @update:model-value="(value: boolean) => emit('change', { remember: value })"
      />
      <div class="spa-text-small k-muted">{{ t('import.remember_mapping_hint') }}</div>
      <q-input
        v-if="file.remember"
        :model-value="pattern"
        :label="t('import.filename_pattern')"
        class="import-settings__pattern"
        @update:model-value="setPattern"
      />
      <a
        href="/settings?tab=import"
        target="_blank"
        rel="noopener"
        class="spa-text-small k-muted"
        >{{ t('import.manage_saved_mappings') }}</a
      >
    </div>
    <slot />
  </q-card>
</template>

<style scoped>
.import-card {
  border-radius: 12px;
  padding: 22px 24px;
}
.import-settings__title {
  margin-bottom: 12px;
}
.import-settings__pickers {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
}
.import-settings__account {
  flex: 1;
  min-width: 16rem;
}
.import-settings__category {
  flex: 1;
  min-width: 12rem;
}
.import-settings__line {
  display: flex;
  align-items: center;
  gap: 4px;
}
.import-settings__remember {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-top: 8px;
}
.import-settings__pattern {
  max-width: 28rem;
}
</style>
