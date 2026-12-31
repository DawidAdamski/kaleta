<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** The family's reminder schedule: on or off, the hour of the run, how far ahead. */
import { Notify } from 'quasar';
import { reactive, ref } from 'vue';
import { api } from '../../../api/client';
import { useFieldErrors } from '../../../components/fieldErrors';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { wholeNumber } from './notificationForm';

type Schedule = components['schemas']['NotificationSettingsResponse'];

const props = defineProps<{ saved: Schedule }>();

const FIELDS = [
  'run_hour',
  'readiness_days_before',
  'subs_review_months',
  'loan_due_days_before',
] as const;
const form = reactive({ ...props.saved });
const saving = ref(false);
const shown = ref(true);
const { clear, errorProps } = useFieldErrors(FIELDS, shown);

async function save(): Promise<void> {
  if (saving.value) return;
  saving.value = true;
  clear();
  const { data } = await api.PUT('/api/v1/notifications/settings', {
    body: {
      enabled: form.enabled,
      run_hour: wholeNumber(form.run_hour),
      readiness_days_before: wholeNumber(form.readiness_days_before),
      subs_review_months: wholeNumber(form.subs_review_months),
      loan_due_days_before: wholeNumber(form.loan_due_days_before),
    },
  });
  saving.value = false;
  if (data === undefined) return;
  Object.assign(form, data);
  Notify.create({ type: 'positive', message: t('notifications.settings.saved') });
}
</script>

<template>
  <section class="k-surface notif-card" aria-labelledby="notif-family-title">
    <h3 id="notif-family-title" class="spa-text-heading k-heading">
      {{ t('notifications.settings.family_title') }}
    </h3>
    <div class="spa-text-body k-muted">{{ t('notifications.settings.family_hint') }}</div>
    <!-- novalidate: the API judges the numbers and shows its refusal at the field. -->
    <form class="notif-form" novalidate @submit.prevent="save">
      <q-toggle v-model="form.enabled" :label="t('notifications.settings.enabled')" />
      <div class="notif-numbers">
        <q-input
          v-model.number="form.run_hour"
          type="number"
          min="0"
          max="23"
          :label="t('notifications.settings.run_hour')"
          v-bind="errorProps('run_hour')"
        />
        <q-input
          v-model.number="form.readiness_days_before"
          type="number"
          min="1"
          max="27"
          :label="t('notifications.settings.readiness_days')"
          v-bind="errorProps('readiness_days_before')"
        />
        <q-input
          v-model.number="form.subs_review_months"
          type="number"
          min="1"
          max="12"
          :label="t('notifications.settings.subs_months')"
          v-bind="errorProps('subs_review_months')"
        />
        <q-input
          v-model.number="form.loan_due_days_before"
          type="number"
          min="1"
          max="60"
          :label="t('notifications.settings.loan_days')"
          v-bind="errorProps('loan_due_days_before')"
        />
      </div>
      <div>
        <q-btn
          type="submit"
          unelevated
          no-caps
          color="primary"
          :loading="saving"
          :label="t('notifications.settings.save')"
        />
      </div>
    </form>
  </section>
</template>

<style scoped>
.notif-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 20px;
  border-radius: 12px;
}
.notif-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.notif-numbers {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 8px 16px;
}
</style>
