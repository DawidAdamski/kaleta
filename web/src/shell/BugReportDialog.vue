<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
// The API has no route that files a report (docs/architecture/screens/shared.md),
// so this dialog offers what works without one: a prefilled GitHub issue. The
// description, the contact address and the logs come with that route.
import { computed, ref } from 'vue';
import { useRoute } from 'vue-router';
import { api } from '../api/client';
import { t } from '../i18n';
import { useShellStore } from '../stores/shell';
import { githubIssueUrl } from './githubIssue';

const shell = useShellStore();
const route = useRoute();
const summary = ref('');
const version = ref('');
const events = ref<string[]>([]);

const context = computed(() => [
  [t('bugreport.context_version'), version.value || '—'],
  [t('bugreport.context_route'), route.path],
]);
const issueUrl = computed(() =>
  githubIssueUrl({
    summary: summary.value,
    version: version.value,
    route: route.path,
    eventIds: events.value,
  }),
);

async function prepare(): Promise<void> {
  summary.value = '';
  events.value = [...shell.eventIds];
  const { data } = await api.GET('/api/v1/health');
  version.value = data?.version ?? '';
}
</script>

<template>
  <q-dialog v-model="shell.reportOpen" @before-show="prepare">
    <q-card class="spa-dialog" data-testid="bug-report">
      <h2 class="spa-dialog-title">{{ t('bugreport.title') }}</h2>
      <p class="k-muted">{{ t('bugreport.intro') }}</p>
      <q-input v-model="summary" :label="t('bugreport.summary_label')" maxlength="120" />
      <h3 class="k-eyebrow spa-section">{{ t('bugreport.events_label') }}</h3>
      <p v-if="events.length === 0" class="k-muted">{{ t('bugreport.no_events') }}</p>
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
      <h3 class="k-eyebrow spa-section">{{ t('bugreport.context_label') }}</h3>
      <dl class="spa-pairs">
        <template v-for="[label, value] in context" :key="label">
          <dt class="k-muted">{{ label }}</dt>
          <dd class="k-mono">{{ value }}</dd>
        </template>
      </dl>
      <div class="spa-row spa-end">
        <q-btn v-close-popup flat :label="t('common.cancel')" />
        <q-btn
          v-close-popup
          unelevated
          color="primary"
          icon="open_in_new"
          :label="t('bugreport.open_github')"
          :href="issueUrl"
          target="_blank"
          rel="noopener"
        />
      </div>
    </q-card>
  </q-dialog>
</template>
