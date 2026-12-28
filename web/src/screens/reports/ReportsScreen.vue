<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The report library: a card for each ready-made report, a link around each card so
 * that Tab reaches it and Enter opens it (KAL-UIX-009), and the way to the builder.
 */
import PageTitle from '../../components/PageTitle.vue';
import { t } from '../../i18n';
import AppLink from '../../shell/AppLink.vue';
import { BUILDER_PATH, REPORTS } from './catalog';
</script>

<template>
  <div class="reports">
    <page-title :title="t('reports_lib.title')" :subtitle="t('reports_lib.intro')" />
    <div class="reports-grid">
      <app-link
        v-for="report in REPORTS"
        :key="report.path"
        :path="report.path"
        class="k-card-link reports-link"
      >
        <q-card flat class="k-surface reports-card">
          <q-icon :name="report.icon" :color="report.colour" size="2rem" />
          <div class="reports-text">
            <div class="k-ink spa-text-subheading">{{ t(report.title) }}</div>
            <div class="k-muted spa-text-small">{{ t(report.description) }}</div>
          </div>
        </q-card>
      </app-link>
    </div>
    <q-separator />
    <div class="reports-builder">
      <q-icon name="build" color="grey-6" />
      <span class="k-muted spa-text-body">{{ t('reports_lib.advanced_builder_hint') }}</span>
      <app-link :path="BUILDER_PATH" class="k-accent-text spa-text-body spa-strong reports-open">
        <q-icon name="open_in_new" size="20px" />
        <span>{{ t('reports_lib.open_builder') }}</span>
      </app-link>
    </div>
  </div>
</template>

<style scoped>
.reports {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.reports-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
}
.reports-link {
  flex: 1 1 256px;
  min-width: 256px;
  max-width: 320px;
  text-decoration: none;
}
.reports-card {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  height: 100%;
  padding: 16px;
  border-radius: 12px;
  cursor: pointer;
}
.reports-text {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}
.reports-builder {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.reports-open {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 8px;
  text-decoration: none;
}
</style>
