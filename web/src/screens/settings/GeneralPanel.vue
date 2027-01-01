<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** General: language, default currency, weekly grouping, budget month, default account. */
import { computed } from 'vue';
import { api } from '../../api/client';
import { useList } from '../../api/list';
import { accountCurrencies, languages } from '../../generated/shared';
import { t } from '../../i18n';
import PreferenceCard from './PreferenceCard.vue';
import { usePreferences, wholeNumber } from './preferences';

type WeekStartMode = 'iso_monday' | 'month_day_1';

const { session, save, forget, errorProps } = usePreferences([
  'language',
  'currency',
  'budget_month_start_day',
  'default_account_id',
]);
const accounts = useList(() => api.GET('/api/v1/accounts/'));

const languageOptions = languages.map((one) => ({ value: one.code, label: one.name }));
const currencyOptions = [...accountCurrencies.offered];
const weekOptions = [
  { value: 'iso_monday', label: t('settings.week_start_mode_iso') },
  { value: 'month_day_1', label: t('settings.week_start_mode_month') },
];
/** "None" first; a stored account that is gone shows as none. */
const accountOptions = computed(() => [
  { value: 0, label: t('settings.default_account_none') },
  ...(accounts.items.value ?? []).map((account) => ({ value: account.id, label: account.name })),
]);
const defaultAccount = computed(() => {
  const chosen = session.value.default_account_id;
  return accountOptions.value.some((option) => option.value === chosen) ? chosen : 0;
});

function saveStartDay(value: string | number | null): void {
  const day = wholeNumber(value);
  if (day === session.value.budget_month_start_day) forget('budget_month_start_day');
  else if (day !== null) void save({ budget_month_start_day: day });
}
</script>

<template>
  <div class="settings-grid">
    <preference-card
      icon="language"
      :title="t('settings.language')"
      :hint="t('settings.language_hint')"
    >
      <q-select
        :model-value="session.language"
        :options="languageOptions"
        emit-value
        map-options
        outlined
        dense
        :label="t('settings.language_label')"
        v-bind="errorProps('language')"
        @update:model-value="(language: string) => save({ language })"
      />
    </preference-card>

    <preference-card
      icon="currency_exchange"
      :title="t('settings.currency')"
      :hint="t('settings.currency_hint')"
    >
      <q-select
        :model-value="session.currency"
        :options="currencyOptions"
        outlined
        dense
        :label="t('settings.currency_label')"
        v-bind="errorProps('currency')"
        @update:model-value="(currency: string) => save({ currency })"
      />
    </preference-card>

    <preference-card
      icon="date_range"
      :title="t('settings.week_start_mode')"
      :hint="t('settings.week_start_mode_hint')"
    >
      <q-select
        :model-value="session.week_start_mode"
        :options="weekOptions"
        emit-value
        map-options
        outlined
        dense
        :label="t('settings.week_start_mode_label')"
        @update:model-value="(mode: WeekStartMode) => save({ week_start_mode: mode })"
      />
    </preference-card>

    <preference-card
      icon="calendar_month"
      :title="t('settings.budget_month_start')"
      :hint="t('settings.budget_month_start_hint')"
    >
      <q-input
        :model-value="session.budget_month_start_day"
        type="number"
        min="1"
        max="28"
        outlined
        dense
        debounce="600"
        :label="t('settings.budget_month_start_label')"
        v-bind="errorProps('budget_month_start_day')"
        @update:model-value="saveStartDay"
      />
    </preference-card>

    <preference-card
      v-if="accounts.items.value !== null && accounts.items.value.length > 0"
      icon="account_balance_wallet"
      :title="t('settings.default_account')"
      :hint="t('settings.default_account_hint')"
    >
      <q-select
        :model-value="defaultAccount"
        :options="accountOptions"
        emit-value
        map-options
        outlined
        dense
        :label="t('settings.default_account_label')"
        v-bind="errorProps('default_account_id')"
        @update:model-value="(id: number) => save({ default_account_id: id === 0 ? null : id })"
      />
    </preference-card>
  </div>
</template>

<style scoped>
.settings-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 16px;
  align-items: start;
}
</style>
