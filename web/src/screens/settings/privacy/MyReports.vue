<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** The member's own newest reports; deleting one withdraws it. */
import { Notify } from 'quasar';
import { watch } from 'vue';
import { api } from '../../../api/client';
import { useList } from '../../../api/list';
import IconButton from '../../../components/IconButton.vue';
import type { components } from '../../../generated/api';
import { t, type MessageKey } from '../../../i18n';
import { useShellStore } from '../../../stores/shell';

type Report = components['schemas']['BugReportResponse'];

const STATUS: Readonly<Record<Report['status'], MessageKey>> = {
  new: 'bugreport.status_new',
  seen: 'bugreport.status_seen',
  closed: 'bugreport.status_closed',
};

const shell = useShellStore();
const { items: reports, reload } = useList(() => api.GET('/api/v1/bug-reports'));

// A report filed from the dialog shows up here without a reload of the page.
watch(
  () => shell.reportsFiled,
  () => void reload(),
);

function filedAt(report: Report): string {
  return report.created_at.slice(0, 16).replace('T', ' ');
}

async function withdraw(report: Report): Promise<void> {
  const { response } = await api.DELETE('/api/v1/bug-reports/{report_id}', {
    params: { path: { report_id: report.report_id } },
  });
  if (response.ok) Notify.create({ type: 'positive', message: t('bugreport.deleted') });
  // Also after a refusal: it may be gone already.
  await reload();
}
</script>

<template>
  <section class="k-surface reports-card" data-testid="my-reports">
    <div class="spa-row">
      <q-icon name="forum" color="primary" size="sm" />
      <h3 class="spa-text-heading k-heading">{{ t('bugreport.my_reports_title') }}</h3>
    </div>
    <p class="spa-text-small k-muted">{{ t('bugreport.my_reports_hint') }}</p>
    <p v-if="reports !== null && reports.length === 0" class="spa-text-body k-muted">
      {{ t('bugreport.my_reports_empty') }}
    </p>
    <ul v-else-if="reports !== null" class="reports-list">
      <li
        v-for="report in reports"
        :key="report.report_id"
        class="spa-row reports-row"
        :data-report-id="report.report_id"
      >
        <span class="spa-text-body k-mono">{{ report.report_id }}</span>
        <span class="spa-text-small k-muted">{{ filedAt(report) }}</span>
        <span class="spa-text-body spa-grow">{{ report.summary }}</span>
        <span class="spa-text-small k-muted">{{ t(STATUS[report.status]) }}</span>
        <icon-button
          icon="delete"
          color="negative"
          :name="t('bugreport.delete_report')"
          @click="withdraw(report)"
        />
      </li>
    </ul>
  </section>
</template>

<style scoped>
.reports-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 20px;
  border-radius: 12px;
}
.reports-list {
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.reports-row {
  flex-wrap: wrap;
}
</style>
