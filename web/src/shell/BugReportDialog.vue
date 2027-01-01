<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * "Report a problem": a form, then the report id. Everything the report carries is
 * listed before it is sent. The log lines are the server's own of this session, and
 * only when the box is ticked; the GitHub link comes from the server, without the
 * description, the contact address or the log lines.
 */
import { Notify } from 'quasar';
import { computed, reactive, ref, toRef } from 'vue';
import { useRoute } from 'vue-router';
import { api } from '../api/client';
import { useFieldErrors } from '../components/fieldErrors';
import type { components } from '../generated/api';
import { t } from '../i18n';
import { useShellStore } from '../stores/shell';

type Filed = components['schemas']['BugReportFiled'];

const shell = useShellStore();
const route = useRoute();
const form = reactive({ summary: '', description: '', contact: '', attachLogs: false });
const events = ref<string[]>([]);
const version = ref('');
const enabled = ref(true);
const filed = ref<Filed | null>(null);
const sending = ref(false);
const { clear, errorProps } = useFieldErrors(
  ['summary', 'description'],
  toRef(shell, 'reportOpen'),
);

const browser = {
  userAgent: navigator.userAgent,
  viewport: () => `${window.innerWidth}x${window.innerHeight}`,
  locale: navigator.language,
};
const context = computed(() => [
  [t('bugreport.context_version'), version.value || '—'],
  [t('bugreport.context_route'), route.path],
  [t('bugreport.context_browser'), browser.userAgent],
  [t('bugreport.context_viewport'), browser.viewport()],
  [t('bugreport.context_locale'), browser.locale],
]);

async function prepare(): Promise<void> {
  Object.assign(form, { summary: '', description: '', contact: '', attachLogs: false });
  events.value = [...shell.eventIds];
  filed.value = null;
  clear();
  const { data } = await api.GET('/api/v1/instance');
  version.value = data?.version ?? '';
  enabled.value = data?.bug_reports_enabled ?? true;
}

async function send(): Promise<void> {
  if (sending.value) return;
  sending.value = true;
  clear();
  try {
    const { data } = await api.POST('/api/v1/bug-reports', {
      body: {
        summary: form.summary,
        description: form.description,
        contact_email: form.contact.trim() || null,
        event_ids: events.value,
        route: route.path,
        user_agent: browser.userAgent,
        viewport: browser.viewport(),
        locale: browser.locale,
        attach_logs: form.attachLogs,
      },
    });
    if (data === undefined) return;
    filed.value = data;
    shell.reportFiled();
  } finally {
    sending.value = false;
  }
}

async function copyReportId(): Promise<void> {
  if (filed.value === null) return;
  await navigator.clipboard.writeText(filed.value.report_id);
  Notify.create({ type: 'positive', message: t('bugreport.copied') });
}
</script>

<template>
  <q-dialog v-model="shell.reportOpen" :aria-label="t('bugreport.title')" @before-show="prepare">
    <q-card class="spa-dialog report-card" data-testid="bug-report">
      <template v-if="filed === null">
        <h2 class="spa-text-heading">{{ t('bugreport.title') }}</h2>
        <p v-if="!enabled" class="spa-text-body k-muted">
          {{ t('errors.bug_report.disabled') }}
        </p>
        <form v-else class="report-form" novalidate @submit.prevent="send">
          <p class="spa-text-small k-muted">{{ t('bugreport.intro') }}</p>
          <q-input
            v-model="form.summary"
            :label="t('bugreport.summary_label')"
            maxlength="120"
            v-bind="errorProps('summary')"
          />
          <q-input
            v-model="form.description"
            type="textarea"
            autogrow
            :label="t('bugreport.description_label')"
            maxlength="5000"
            v-bind="errorProps('description')"
          />
          <q-input v-model="form.contact" :label="t('bugreport.contact_label')" maxlength="320" />
          <h3 class="spa-text-subheading">{{ t('bugreport.events_label') }}</h3>
          <p v-if="events.length === 0" class="spa-text-small k-muted">
            {{ t('bugreport.no_events') }}
          </p>
          <div v-else>
            <q-chip
              v-for="id in events"
              :key="id"
              outline
              dense
              removable
              icon="bug_report"
              :label="id"
              @remove="events = events.filter((other) => other !== id)"
            />
          </div>
          <h3 class="spa-text-subheading">{{ t('bugreport.context_label') }}</h3>
          <dl class="spa-pairs spa-text-small">
            <template v-for="[label, value] in context" :key="label">
              <dt class="k-muted">{{ label }}</dt>
              <dd class="k-mono">{{ value }}</dd>
            </template>
          </dl>
          <q-checkbox v-model="form.attachLogs" :label="t('bugreport.attach_logs')" />
          <p class="spa-text-small k-muted">{{ t('bugreport.privacy_note') }}</p>
          <div class="spa-dialog-actions">
            <q-btn v-close-popup flat color="primary" :label="t('common.cancel')" />
            <q-btn
              type="submit"
              unelevated
              color="primary"
              icon="send"
              :loading="sending"
              :label="t('bugreport.submit')"
            />
          </div>
        </form>
        <div v-if="!enabled" class="spa-dialog-actions">
          <q-btn v-close-popup flat color="primary" :label="t('common.close')" />
        </div>
      </template>
      <template v-else>
        <h2 class="spa-text-heading">{{ t('bugreport.submitted_title') }}</h2>
        <p class="spa-text-small k-muted">{{ t('bugreport.submitted_hint') }}</p>
        <p class="spa-text-subheading k-mono" data-testid="report-id">
          {{ t('bugreport.report_id_label', { report_id: filed.report_id }) }}
        </p>
        <div class="spa-dialog-actions">
          <q-btn
            flat
            color="primary"
            icon="content_copy"
            :label="t('bugreport.copy_report_id')"
            @click="copyReportId"
          />
          <q-btn
            outline
            color="primary"
            icon="open_in_new"
            :label="t('bugreport.open_github')"
            :href="filed.github_issue_url"
            target="_blank"
            rel="noopener"
          />
          <q-btn v-close-popup unelevated color="primary" :label="t('common.close')" />
        </div>
      </template>
    </q-card>
  </q-dialog>
</template>

<style scoped>
.report-card,
.report-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
</style>
