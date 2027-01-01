<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Settings, at `/settings/<tab>`. All eleven tabs stand in the bar in their order;
 * one the SPA does not show yet is an ordinary link to NiceGUI's
 * `/settings?tab=<name>`. The server sends an unknown or unported name away before
 * this page loads; here the same holds for a change of address inside the app.
 */
import { computed, defineAsyncComponent, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import PageTitle from '../../components/PageTitle.vue';
import { settingsTabs } from '../../generated/shared';
import { t } from '../../i18n';
import { panels } from './panels';
import { settingsTabHref, settingsTabName } from './settingsTabs';

const route = useRoute();
const router = useRouter();

const tab = computed(() => settingsTabName(route.params.tab));
const panel = computed(() => {
  const load = panels[tab.value];
  return load === undefined ? null : defineAsyncComponent(load);
});

watch(
  () => route.params.tab,
  (asked) => {
    const href = settingsTabHref(tab.value);
    if (!panels[tab.value]) window.location.assign(href);
    else if (asked !== tab.value) void router.replace(href);
  },
  { immediate: true },
);
</script>

<template>
  <div class="settings-screen">
    <page-title :title="t('settings.title')" />
    <div class="k-tab-row">
      <q-tabs
        :model-value="tab"
        dense
        no-caps
        align="left"
        outside-arrows
        mobile-arrows
        indicator-color="transparent"
        class="k-tabs"
      >
        <template v-for="entry in settingsTabs" :key="entry.name">
          <q-route-tab
            v-if="entry.name in panels"
            :name="entry.name"
            :icon="entry.icon"
            :label="t(entry.labelKey)"
            :to="settingsTabHref(entry.name)"
            replace
          />
          <q-route-tab
            v-else
            :name="entry.name"
            :icon="entry.icon"
            :label="t(entry.labelKey)"
            :href="settingsTabHref(entry.name)"
          />
        </template>
      </q-tabs>
    </div>
    <component :is="panel" v-if="panel !== null" :key="tab" />
  </div>
</template>

<style scoped>
.settings-screen {
  display: flex;
  flex-direction: column;
  gap: 22px;
}
</style>
