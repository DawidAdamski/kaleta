<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * How the member receives reminders. A saved webhook address and SMTP password are
 * never sent back; their fields start empty, and empty keeps what is saved.
 */
import { Notify } from 'quasar';
import { reactive, ref, watch } from 'vue';
import { api } from '../../../api/client';
import { useFieldErrors } from '../../../components/fieldErrors';
import type { components } from '../../../generated/api';
import { t, type MessageKey } from '../../../i18n';
import { timeText, timeValue, wholeNumber } from './notificationForm';

type Channels = components['schemas']['NotificationPreferencesResponse'];
type Kind = components['schemas']['NotificationKind'];

const props = defineProps<{ saved: Channels }>();

const SMTP = ['smtp_host', 'smtp_port', 'smtp_username', 'smtp_password', 'smtp_from'] as const;
const FIELDS = ['webhook_url', 'quiet_start', 'quiet_end', ...SMTP] as const;

const current = ref<Channels>(props.saved);
const form = reactive({
  in_app: true,
  email: false,
  messenger: false,
  delivered: [] as Kind[],
  quiet_start: '',
  quiet_end: '',
  webhook_url: '',
  smtp_host: '',
  smtp_port: 587 as number | string,
  smtp_username: '',
  smtp_password: '',
  smtp_from: '',
});
const smtpOpen = ref(false);
const saving = ref(false);
const shown = ref(true);
const { clear, errorProps } = useFieldErrors(FIELDS, shown);

function fill(saved: Channels): void {
  current.value = saved;
  Object.assign(form, {
    in_app: saved.in_app,
    email: saved.email,
    messenger: saved.messenger,
    delivered: saved.mutable_kinds.filter((kind) => !saved.muted_kinds.includes(kind)),
    quiet_start: timeText(saved.quiet_start),
    quiet_end: timeText(saved.quiet_end),
    webhook_url: '',
    smtp_host: saved.smtp_host ?? '',
    smtp_port: saved.smtp_port,
    smtp_username: saved.smtp_username ?? '',
    smtp_password: '',
    smtp_from: saved.smtp_from ?? '',
  });
}
fill(props.saved);

/** A refusal must not land in a part of the form that is folded away. */
watch(
  () => SMTP.some((name) => errorProps(name).error),
  (refused) => {
    if (refused) smtpOpen.value = true;
  },
);

function kindName(kind: Kind): string {
  return t(`notifications.kind_names.${kind}` as MessageKey);
}

/** The fields of the member's own channels. An empty port keeps the saved one. */
function ownChannels() {
  return {
    messenger: form.messenger,
    webhook_url: form.webhook_url,
    smtp_host: form.smtp_host,
    smtp_port: form.smtp_port === '' ? null : wholeNumber(form.smtp_port),
    smtp_username: form.smtp_username,
    smtp_password: form.smtp_password,
    smtp_from: form.smtp_from,
  };
}

async function save(): Promise<void> {
  if (saving.value) return;
  saving.value = true;
  clear();
  const offered = current.value.mutable_kinds;
  const { data } = await api.PUT('/api/v1/notifications/preferences', {
    body: {
      in_app: form.in_app,
      email: form.email,
      muted_kinds: [
        // Kinds this form does not offer stay as they are.
        ...current.value.muted_kinds.filter((kind) => !offered.includes(kind)),
        ...offered.filter((kind) => !form.delivered.includes(kind)),
      ],
      quiet_start: timeValue(form.quiet_start),
      quiet_end: timeValue(form.quiet_end),
      // The API refuses these fields while the instance does not offer them.
      ...(current.value.custom_channels_allowed ? ownChannels() : {}),
    },
  });
  saving.value = false;
  if (data === undefined) return;
  fill(data);
  Notify.create({ type: 'positive', message: t('notifications.settings.saved') });
}
</script>

<template>
  <section class="k-surface notif-card" aria-labelledby="notif-member-title">
    <h3 id="notif-member-title" class="spa-text-heading k-heading">
      {{ t('notifications.settings.member_title') }}
    </h3>
    <div class="spa-text-body k-muted">{{ t('notifications.settings.member_hint') }}</div>
    <!-- novalidate: the API judges every field, and a browser check of a folded field would
         stop the save without a word. -->
    <form class="notif-form" novalidate @submit.prevent="save">
      <q-checkbox v-model="form.in_app" :label="t('notifications.settings.in_app')" />
      <q-checkbox
        v-model="form.email"
        :disable="current.email_address === null"
        :label="
          current.email_address === null
            ? t('notifications.settings.email_no_address')
            : t('notifications.settings.email', { email: current.email_address })
        "
      />
      <div v-if="!current.email_ready" class="spa-text-small k-muted">
        {{ t('notifications.settings.email_no_server') }}
      </div>

      <template v-if="current.custom_channels_allowed">
        <q-checkbox v-model="form.messenger" :label="t('notifications.settings.messenger')" />
        <q-input
          v-model="form.webhook_url"
          type="url"
          autocomplete="off"
          :label="t('notifications.settings.webhook_url')"
          :hint="current.webhook_set ? t('notifications.settings.webhook_set') : undefined"
          v-bind="errorProps('webhook_url')"
        />
        <q-expansion-item
          v-model="smtpOpen"
          icon="dns"
          :label="t('notifications.settings.smtp_title')"
        >
          <div class="notif-smtp">
            <q-input
              v-model="form.smtp_host"
              :label="t('notifications.settings.smtp_host')"
              v-bind="errorProps('smtp_host')"
            />
            <q-input
              v-model.number="form.smtp_port"
              type="number"
              min="1"
              max="65535"
              :label="t('notifications.settings.smtp_port')"
              v-bind="errorProps('smtp_port')"
            />
            <q-input
              v-model="form.smtp_username"
              autocomplete="off"
              :label="t('notifications.settings.smtp_username')"
              v-bind="errorProps('smtp_username')"
            />
            <q-input
              v-model="form.smtp_password"
              type="password"
              autocomplete="new-password"
              :label="t('notifications.settings.smtp_password')"
              :hint="
                current.smtp_password_set
                  ? t('notifications.settings.smtp_password_set')
                  : undefined
              "
              v-bind="errorProps('smtp_password')"
            />
            <q-input
              v-model="form.smtp_from"
              :label="t('notifications.settings.smtp_from')"
              v-bind="errorProps('smtp_from')"
            />
          </div>
        </q-expansion-item>
      </template>

      <h4 class="spa-text-subheading k-heading">{{ t('notifications.settings.kinds_title') }}</h4>
      <div class="notif-kinds">
        <q-checkbox
          v-for="kind in current.mutable_kinds"
          :key="kind"
          v-model="form.delivered"
          :val="kind"
          :label="kindName(kind)"
        />
      </div>

      <h4 class="spa-text-subheading k-heading">{{ t('notifications.settings.quiet_title') }}</h4>
      <div class="spa-text-small k-muted">{{ t('notifications.settings.quiet_hint') }}</div>
      <div class="notif-quiet">
        <q-input
          v-model="form.quiet_start"
          type="time"
          stack-label
          :label="t('notifications.settings.quiet_start')"
          v-bind="errorProps('quiet_start')"
        />
        <q-input
          v-model="form.quiet_end"
          type="time"
          stack-label
          :label="t('notifications.settings.quiet_end')"
          v-bind="errorProps('quiet_end')"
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
  gap: 8px;
}
.notif-form h4 {
  margin: 8px 0 0;
}
.notif-smtp {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 16px;
}
.notif-kinds {
  display: flex;
  flex-direction: column;
}
.notif-quiet {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
}
.notif-quiet > * {
  width: 160px;
}
</style>
