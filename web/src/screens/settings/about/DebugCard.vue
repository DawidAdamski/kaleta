<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The debug report, read afresh for each copy: the log lines and the session keys
 * move while the page is open, and a pasted report should be what is true now.
 */
import { onMounted, shallowRef } from 'vue';
import { api } from '../../../api/client';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';

type Report = components['schemas']['DebugReportResponse'];

const emit = defineEmits<{ copied: [] }>();
const report = shallowRef<Report | null>(null);

async function load(): Promise<Report | null> {
  const { data } = await api.GET('/api/v1/instance/debug');
  report.value = data ?? null;
  return report.value;
}

onMounted(load);

async function copy(): Promise<void> {
  const fresh = await load();
  if (fresh === null) return;
  await navigator.clipboard.writeText(fresh.markdown);
  emit('copied');
}
</script>

<template>
  <section class="k-surface debug-card" data-testid="debug-card">
    <div class="spa-row">
      <q-icon name="bug_report" color="primary" size="sm" />
      <h3 class="spa-text-heading k-heading">{{ t('settings.debug_title') }}</h3>
    </div>
    <p class="spa-text-small k-muted">{{ t('settings.debug_hint') }}</p>
    <div class="spa-row">
      <q-btn
        unelevated
        color="primary"
        icon="content_copy"
        :label="t('settings.debug_copy')"
        @click="copy"
      />
    </div>
    <q-expansion-item v-if="report !== null" icon="list" :label="t('settings.debug_details')">
      <div v-for="section in report.sections" :key="section.title" class="debug-section">
        <h4 class="spa-text-subheading">{{ section.title }}</h4>
        <dl v-if="section.rows.length > 0" class="spa-pairs spa-text-small">
          <template v-for="row in section.rows" :key="row.key">
            <dt class="k-mono">{{ row.key }}</dt>
            <dd class="k-mono">{{ row.value || '—' }}</dd>
          </template>
        </dl>
        <pre v-else-if="section.lines.length > 0" class="spa-text-small k-mono debug-lines">{{
          section.lines.join('\n')
        }}</pre>
        <p v-else class="spa-text-small k-muted">{{ section.empty_note }}</p>
      </div>
    </q-expansion-item>
  </section>
</template>

<style scoped>
.debug-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 20px;
  border-radius: 12px;
}
.debug-section {
  margin-top: 12px;
}
.debug-lines {
  margin: 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
</style>
