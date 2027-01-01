<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { storeToRefs } from 'pinia';
import { computed, onMounted, reactive, ref } from 'vue';
import { api } from '../api/client';
import { navGroups, navPinned } from '../generated/shared';
import { t } from '../i18n';
import { useSessionStore } from '../stores/session';
import { useShellStore } from '../stores/shell';
import NavEntry from './NavEntry.vue';
import type { Destination } from './navigation';

const { drawerOpen, drawerMini } = storeToRefs(useShellStore());
const closed = reactive(
  new Set<string>(navGroups.filter((g) => g.collapsed).map((g) => g.labelKey)),
);
const version = ref('');
const { session } = storeToRefs(useSessionStore());

/** Below the index, as in views/layout.py: the API docs when served, /admin for an administrator. */
const apiDocs: Destination = { icon: 'api', path: '/api-docs', labelKey: 'nav.api_docs' };
const admin: Destination = { icon: 'admin_panel_settings', path: '/admin', labelKey: 'nav.admin' };
const showApiDocs = computed(() => session.value?.api_docs === true);
const showAdmin = computed(() => session.value?.instance_admin === true);

function toggle(group: string): void {
  if (!closed.delete(group)) closed.add(group);
}

onMounted(async () => {
  const { data } = await api.GET('/api/v1/health');
  version.value = data?.version ? `v${data.version}` : '';
});
</script>

<template>
  <!-- Geometry of artboards 1c (236px) and 2a (64px), as in views/layout.py. The rail is
       65: the artboard draws 64px of rail and its 1px rule outside it (no border-box), and
       Quasar counts the rule in. -->
  <q-drawer
    v-model="drawerOpen"
    class="k-drawer spa-drawer"
    show-if-above
    :width="236"
    :breakpoint="767"
    :mini="drawerMini"
    :mini-width="65"
  >
    <nav class="spa-nav" :aria-label="t('nav.navigation')">
      <nav-entry v-for="entry in navPinned" :key="entry.path" :entry="entry" pinned />
      <template v-for="group in navGroups" :key="group.labelKey">
        <!-- The mini rail of `2a` has no group headings: a short rule stands between groups. -->
        <q-separator v-if="drawerMini" class="nav-rule" />
        <button
          type="button"
          class="k-plain-button k-nav-row spa-nav-row"
          :aria-expanded="!closed.has(group.labelKey)"
          @click="toggle(group.labelKey)"
        >
          <span class="k-nav-group spa-grow">{{ t(group.labelKey) }}</span>
          <q-icon
            :name="closed.has(group.labelKey) ? 'keyboard_arrow_down' : 'keyboard_arrow_up'"
            size="xs"
            class="k-muted"
          />
        </button>
        <div v-if="!closed.has(group.labelKey)" class="spa-nav-group">
          <nav-entry v-for="entry in group.items" :key="entry.path" :entry="entry" />
        </div>
      </template>
      <template v-if="showApiDocs || showAdmin">
        <q-separator class="nav-rule nav-rule--tail" />
        <nav-entry v-if="showApiDocs" :entry="apiDocs" new-tab />
        <nav-entry v-if="showAdmin" :entry="admin" />
      </template>
    </nav>
    <div class="k-app-version k-mono">{{ version }}</div>
  </q-drawer>
</template>

<style scoped>
.spa-nav .nav-rule {
  width: 28px;
  margin: 7px auto;
  background: var(--k-rule);
}
/* The hairline of views/layout.py (mx-6 mt-4 mb-1, 60%); the rail keeps the short rule. */
.spa-drawer:not(.q-drawer--mini) .spa-nav .nav-rule--tail {
  width: auto;
  margin: 16px 24px 4px;
  opacity: 0.6;
}
</style>
