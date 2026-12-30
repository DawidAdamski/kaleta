<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** The frame of every ported screen: `page_layout` of views/layout.py. */
import { computed, watchEffect } from 'vue';
import { useRoute } from 'vue-router';
import { t } from '../i18n';
import BugReportDialog from './BugReportDialog.vue';
import CommandPalette from './CommandPalette.vue';
import DemoBanner from './DemoBanner.vue';
import NavDrawer from './NavDrawer.vue';
import ShellHeader from './ShellHeader.vue';
import ShortcutsDialog from './ShortcutsDialog.vue';
import { useShortcuts } from './shortcuts';
import TabBar from './TabBar.vue';

const route = useRoute();
const title = computed(() => (route.meta.titleKey ? t(route.meta.titleKey) : ''));

watchEffect(() => {
  document.title = title.value === '' ? 'Kaleta' : `${title.value} · Kaleta`;
});
useShortcuts();
</script>

<template>
  <q-layout view="hHh LpR fFf" class="k-ground" data-testid="spa-shell">
    <shell-header :title="title" />
    <nav-drawer />
    <q-page-container>
      <main class="k-page spa-page">
        <demo-banner />
        <router-view />
        <div class="k-tabbar-spacer" />
      </main>
    </q-page-container>
    <tab-bar />
    <command-palette />
    <shortcuts-dialog />
    <bug-report-dialog />
  </q-layout>
</template>
