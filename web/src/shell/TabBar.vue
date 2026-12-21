<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { useRoute } from 'vue-router';
import { tabBar } from '../generated/shared';
import { t } from '../i18n';
import { useShellStore } from '../stores/shell';
import AppLink from './AppLink.vue';
import { isActive } from './navigation';

const shell = useShellStore();
const route = useRoute();

function current(path: string): 'page' | undefined {
  // The add button leads to a dialog, not to a place one can be at.
  return !path.includes('?') && isActive(path, route.path) ? 'page' : undefined;
}
</script>

<template>
  <!-- Hidden above the phone's breakpoint by the rule of .k-tabbar itself. -->
  <nav class="k-tabbar" :aria-label="t('nav.tab_bar')">
    <template v-for="tab in tabBar" :key="tab.labelKey">
      <button
        v-if="tab.path === null"
        type="button"
        class="k-tabbar-item"
        :data-tab="tab.labelKey"
        @click="shell.drawerOpen = !shell.drawerOpen"
      >
        <q-icon :name="tab.icon" size="1.35rem" />
        <span>{{ t(tab.labelKey) }}</span>
      </button>
      <app-link
        v-else
        :path="tab.path"
        class="k-tabbar-item"
        :class="{ 'k-tabbar-item--active': current(tab.path) }"
        :data-tab="tab.labelKey"
        :aria-label="t(tab.labelKey)"
        :aria-current="current(tab.path)"
      >
        <span v-if="tab.icon === 'add'" class="k-tabbar-add">
          <q-icon :name="tab.icon" size="1.4rem" />
        </span>
        <template v-else>
          <q-icon :name="tab.icon" size="1.35rem" />
          <span>{{ t(tab.labelKey) }}</span>
        </template>
      </app-link>
    </template>
  </nav>
</template>
