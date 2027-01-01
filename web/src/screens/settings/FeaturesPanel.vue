<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Features: the wizard's reset, the detectors' windows, the ledger, transfers and import. */
import { Notify } from 'quasar';
import { api } from '../../api/client';
import { preferenceChoices } from '../../generated/shared';
import { t, type MessageKey } from '../../i18n';
import PayeeAutoMerge from './PayeeAutoMerge.vue';
import PreferenceCard from './PreferenceCard.vue';
import { usePreferences, wholeNumber, type PreferencesUpdate } from './preferences';

type WholeField =
  | 'subscriptions_detector_days'
  | 'housekeeping_duplicate_days'
  | 'payment_calendar_overdue_days'
  | 'transfer_pairing_days'
  | 'payee_dedupe_max_distance';

const { session, save, forget, errorProps } = usePreferences([
  'subscriptions_detector_days',
  'housekeeping_duplicate_days',
  'payment_calendar_overdue_days',
  'transfer_pairing_days',
  'transfer_amount_tolerance',
  'payee_dedupe_max_distance',
]);

const upcomingLabels: Readonly<Record<number, MessageKey>> = {
  0: 'settings.show_upcoming_off',
  7: 'settings.show_upcoming_7',
  30: 'settings.show_upcoming_30',
};
const groupingLabels: Readonly<Record<string, MessageKey>> = {
  none: 'transactions.group_none',
  week: 'transactions.group_week',
  month: 'transactions.group_month',
};
// The choices are the API's (`preferenceChoices`); a new one without a label shows its value.
const upcomingOptions = preferenceChoices.upcomingDays.map((days) => ({
  value: days,
  label: upcomingLabels[days] === undefined ? String(days) : t(upcomingLabels[days]),
}));
const pageSizeOptions = preferenceChoices.pageSizes.map((size) => ({
  value: size,
  label: String(size),
}));
const groupingOptions = preferenceChoices.groupings.map((grouping) => ({
  value: grouping,
  label: groupingLabels[grouping] === undefined ? grouping : t(groupingLabels[grouping]),
}));

/** A cleared field saves nothing: the old page stored 0, which readers took for unset. */
function saveWhole(field: WholeField, value: string | number | null): void {
  const number = wholeNumber(value);
  if (number === session.value[field]) forget(field);
  else if (number !== null) void save({ [field]: number } as PreferencesUpdate);
}

function saveTolerance(value: string | number | null): void {
  if (value === null || value === '') return;
  const amount = Number(value);
  if (Number.isNaN(amount)) return;
  if (amount === Number(session.value.transfer_amount_tolerance)) {
    forget('transfer_amount_tolerance');
    return;
  }
  void save({ transfer_amount_tolerance: amount.toFixed(2) });
}

async function resetGettingStarted(): Promise<void> {
  const { response } = await api.POST('/api/v1/session/getting-started/reset');
  if (response.ok) Notify.create({ type: 'positive', message: t('settings.wizard_reset_done') });
}
</script>

<template>
  <div class="features">
    <preference-card
      icon="auto_awesome"
      :title="t('settings.wizard_title')"
      :hint="t('settings.wizard_hint')"
    >
      <div>
        <q-btn
          outline
          no-caps
          color="primary"
          icon="replay"
          :label="t('settings.wizard_reset_btn')"
          @click="resetGettingStarted"
        />
      </div>
    </preference-card>

    <preference-card
      icon="subscriptions"
      :title="t('settings.subscriptions_title')"
      :hint="t('settings.subscriptions_hint')"
    >
      <q-input
        :model-value="session.subscriptions_detector_days"
        type="number"
        min="30"
        max="1825"
        step="30"
        outlined
        dense
        debounce="600"
        class="features-number"
        :label="t('settings.subscriptions_detector_days')"
        v-bind="errorProps('subscriptions_detector_days')"
        @update:model-value="(value) => saveWhole('subscriptions_detector_days', value)"
      />
    </preference-card>

    <preference-card
      icon="cleaning_services"
      :title="t('settings.housekeeping_title')"
      :hint="t('settings.housekeeping_hint')"
    >
      <q-input
        :model-value="session.housekeeping_duplicate_days"
        type="number"
        min="30"
        max="1825"
        step="30"
        outlined
        dense
        debounce="600"
        class="features-number"
        :label="t('settings.housekeeping_duplicate_days')"
        v-bind="errorProps('housekeeping_duplicate_days')"
        @update:model-value="(value) => saveWhole('housekeeping_duplicate_days', value)"
      />
      <payee-auto-merge />
    </preference-card>

    <preference-card
      icon="calendar_month"
      :title="t('settings.payment_calendar_title')"
      :hint="t('settings.payment_calendar_hint')"
    >
      <q-input
        :model-value="session.payment_calendar_overdue_days"
        type="number"
        min="1"
        max="180"
        outlined
        dense
        debounce="600"
        class="features-number"
        :label="t('settings.payment_calendar_overdue_days')"
        v-bind="errorProps('payment_calendar_overdue_days')"
        @update:model-value="(value) => saveWhole('payment_calendar_overdue_days', value)"
      />
    </preference-card>

    <preference-card
      icon="publish"
      :title="t('settings.auto_post_due_title')"
      :hint="t('settings.auto_post_due_hint')"
    >
      <q-toggle
        :model-value="session.auto_post_due_on_startup"
        :label="t('settings.auto_post_due')"
        @update:model-value="(on: boolean) => save({ auto_post_due_on_startup: on })"
      />
    </preference-card>

    <preference-card
      icon="schedule"
      :title="t('settings.show_upcoming_title')"
      :hint="t('settings.show_upcoming_hint')"
    >
      <div class="spa-text-body">{{ t('settings.show_upcoming') }}</div>
      <div>
        <q-btn-toggle
          :model-value="session.transactions_upcoming_days"
          :options="upcomingOptions"
          dense
          no-caps
          unelevated
          toggle-color="primary"
          role="group"
          :aria-label="t('settings.show_upcoming')"
          @update:model-value="(days: 0 | 7 | 30) => save({ transactions_upcoming_days: days })"
        />
      </div>
    </preference-card>

    <preference-card
      icon="view_list"
      :title="t('settings.ledger_display_title')"
      :hint="t('settings.ledger_display_hint')"
    >
      <div class="spa-text-body">{{ t('settings.ledger_page_size') }}</div>
      <div>
        <q-btn-toggle
          :model-value="session.transactions_page_size"
          :options="pageSizeOptions"
          dense
          no-caps
          unelevated
          toggle-color="primary"
          role="group"
          :aria-label="t('settings.ledger_page_size')"
          @update:model-value="
            (size: 50 | 100 | 200 | 500) => save({ transactions_page_size: size })
          "
        />
      </div>
      <div class="spa-text-body">{{ t('settings.ledger_grouping') }}</div>
      <div>
        <q-btn-toggle
          :model-value="session.transactions_grouping"
          :options="groupingOptions"
          dense
          no-caps
          unelevated
          toggle-color="primary"
          role="group"
          :aria-label="t('settings.ledger_grouping')"
          @update:model-value="
            (grouping: 'none' | 'week' | 'month') => save({ transactions_grouping: grouping })
          "
        />
      </div>
    </preference-card>

    <preference-card
      icon="swap_horiz"
      :title="t('settings.transfer_pairing_title')"
      :hint="t('settings.transfer_pairing_hint')"
    >
      <q-input
        :model-value="session.transfer_pairing_days"
        type="number"
        min="0"
        max="30"
        outlined
        dense
        debounce="600"
        class="features-number"
        :label="t('settings.transfer_pairing_days')"
        v-bind="errorProps('transfer_pairing_days')"
        @update:model-value="(value) => saveWhole('transfer_pairing_days', value)"
      />
      <q-input
        :model-value="session.transfer_amount_tolerance"
        type="number"
        min="0"
        max="100"
        step="0.01"
        outlined
        dense
        debounce="600"
        class="features-number"
        :label="t('settings.transfer_amount_tolerance')"
        v-bind="errorProps('transfer_amount_tolerance')"
        @update:model-value="saveTolerance"
      />
    </preference-card>

    <preference-card
      icon="groups"
      :title="t('settings.payee_dedupe_title')"
      :hint="t('settings.payee_dedupe_hint')"
    >
      <q-input
        :model-value="session.payee_dedupe_max_distance"
        type="number"
        min="1"
        max="5"
        outlined
        dense
        debounce="600"
        class="features-number"
        :label="t('settings.payee_dedupe_max_distance')"
        v-bind="errorProps('payee_dedupe_max_distance')"
        @update:model-value="(value) => saveWhole('payee_dedupe_max_distance', value)"
      />
    </preference-card>

    <preference-card
      icon="upload_file"
      :title="t('settings.import_defaults_title')"
      :hint="t('settings.import_defaults_hint')"
    >
      <q-toggle
        :model-value="session.import_skip_duplicates_default"
        :label="t('settings.import_skip_duplicates_default')"
        @update:model-value="(on: boolean) => save({ import_skip_duplicates_default: on })"
      />
    </preference-card>
  </div>
</template>

<style scoped>
.features {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.features-number {
  max-width: 240px;
}
</style>
