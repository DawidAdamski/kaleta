<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { computed } from 'vue';
import { api } from '../api/client';
import { holdForSignOut, leave } from '../browser';
import { t } from '../i18n';
import { useSessionStore } from '../stores/session';
import { useShellStore } from '../stores/shell';
import { initials } from './initials';

const shell = useShellStore();
const name = computed(() => useSessionStore().session?.username ?? '');
const short = computed(() => initials(name.value));

/** The page is left whole: nothing the member saw stays in this tab's memory. */
async function signOut(): Promise<void> {
  holdForSignOut(true);
  const { response } = await api.DELETE('/api/v1/session');
  if (response.ok) leave('/login');
  else holdForSignOut(false);
}
</script>

<template>
  <q-btn flat dense no-caps class="k-avatar" :label="short" :aria-label="`${short} ${name}`">
    <q-tooltip>{{ name }}</q-tooltip>
    <q-menu>
      <q-list>
        <q-item disable>
          <q-item-section>{{ name }}</q-item-section>
        </q-item>
        <q-item v-close-popup clickable @click="shell.reportOpen = true">
          <q-item-section>{{ t('bugreport.menu_item') }}</q-item-section>
        </q-item>
        <q-item v-close-popup clickable @click="signOut">
          <q-item-section>{{ t('auth.logout') }}</q-item-section>
        </q-item>
      </q-list>
    </q-menu>
  </q-btn>
</template>
