<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Appearance: the theme and how the sidebar opens; the same keys as the header's buttons. */
import { useQuasar } from 'quasar';
import { t } from '../../i18n';
import { useShellStore } from '../../stores/shell';
import PreferenceCard from './PreferenceCard.vue';
import { usePreferences } from './preferences';

const $q = useQuasar();
const shell = useShellStore();
const { session, save } = usePreferences();

const themeOptions = [
  { value: false, label: t('settings.theme_light') },
  { value: true, label: t('settings.theme_dark') },
];
const sidebarOptions = [
  { value: false, label: t('settings.sidebar_expanded') },
  { value: true, label: t('settings.sidebar_collapsed') },
];

async function setTheme(dark: boolean): Promise<void> {
  if (await save({ dark_mode: dark })) $q.dark.set(dark);
}

async function setSidebar(mini: boolean): Promise<void> {
  if (await save({ sidebar_mini: mini })) shell.drawerMini = mini;
}
</script>

<template>
  <div class="settings-grid">
    <preference-card icon="dark_mode" :title="t('settings.theme')" :hint="t('settings.theme_hint')">
      <q-btn-toggle
        :model-value="session.dark_mode"
        :options="themeOptions"
        no-caps
        unelevated
        spread
        toggle-color="primary"
        role="group"
        :aria-label="t('settings.theme')"
        @update:model-value="setTheme"
      />
    </preference-card>

    <preference-card icon="menu" :title="t('settings.sidebar')" :hint="t('settings.sidebar_hint')">
      <q-btn-toggle
        :model-value="session.sidebar_mini"
        :options="sidebarOptions"
        no-caps
        unelevated
        spread
        toggle-color="primary"
        role="group"
        :aria-label="t('settings.sidebar')"
        @update:model-value="setSidebar"
      />
    </preference-card>
  </div>
</template>

<style scoped>
.settings-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 16px;
  align-items: start;
}
</style>
