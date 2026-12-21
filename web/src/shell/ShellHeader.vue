<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { useQuasar } from 'quasar';
import { api } from '../api/client';
import type { components } from '../generated/api';
import { t } from '../i18n';
import { useShellStore } from '../stores/shell';
import AccountMenu from './AccountMenu.vue';
import IconButton from '../components/IconButton.vue';
import NotificationBell from './NotificationBell.vue';

defineProps<{ title: string }>();
const $q = useQuasar();
const shell = useShellStore();

/** One write at a time, so that the last click is also the last one kept. */
let writes: Promise<unknown> = Promise.resolve();

function keep(body: components['schemas']['DisplayPreferencesUpdate']): void {
  writes = writes.then(() => api.PATCH('/api/v1/session', { body }));
}

/** Changed on the page at once, and kept for the next one, whichever half draws it. */
function toggleDark(): void {
  $q.dark.toggle();
  keep({ dark_mode: $q.dark.isActive });
}

function toggleSidebar(): void {
  shell.drawerMini = !shell.drawerMini;
  keep({ sidebar_mini: shell.drawerMini });
}
</script>

<template>
  <q-header class="k-header spa-header">
    <div class="k-drawer-controls">
      <icon-button
        icon="menu"
        :name="t('nav.navigation')"
        color="primary"
        @click="shell.drawerOpen = !shell.drawerOpen"
      />
    </div>
    <span class="k-wordmark k-heading spa-wordmark">Kaleta</span>
    <span class="k-header-divider" />
    <h1 class="k-header-page spa-page-name">{{ title }}</h1>
    <icon-button
      :icon="shell.drawerMini ? 'chevron_right' : 'chevron_left'"
      :name="t('common.toggle_sidebar')"
      class="k-mini-toggle k-header-icon"
      data-drawer-mini-toggle
      @click="toggleSidebar"
    />
    <q-space />
    <q-btn
      flat
      dense
      no-caps
      icon="search"
      :label="t('nav.palette_open')"
      class="k-header-search"
      data-palette-open
      @click="shell.paletteOpen = true"
    />
    <icon-button
      icon="search"
      :name="t('nav.palette_open')"
      color="primary"
      class="k-phone-search"
      @click="shell.paletteOpen = true"
    />
    <notification-bell />
    <icon-button
      :icon="$q.dark.isActive ? 'light_mode' : 'dark_mode'"
      :name="t('common.toggle_dark')"
      class="k-header-icon"
      data-testid="dark-toggle"
      @click="toggleDark"
    />
    <account-menu />
  </q-header>
</template>
