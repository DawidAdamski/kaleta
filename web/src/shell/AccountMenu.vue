<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { computed } from 'vue';
import { t } from '../i18n';
import { useSessionStore } from '../stores/session';
import { useShellStore } from '../stores/shell';
import { initials } from './initials';

// No "Log out" here yet: signing out has no route a page could call. It comes
// with plan spa-screens-identity, and is needed before the first ported screen.
const shell = useShellStore();
const name = computed(() => useSessionStore().session?.userName ?? '');
</script>

<template>
  <q-btn flat dense no-caps class="k-avatar" :label="initials(name)" :aria-label="name">
    <q-menu>
      <q-list>
        <q-item disable>
          <q-item-section>{{ name }}</q-item-section>
        </q-item>
        <q-item v-close-popup clickable @click="shell.reportOpen = true">
          <q-item-section>{{ t('bugreport.menu_item') }}</q-item-section>
        </q-item>
      </q-list>
    </q-menu>
  </q-btn>
</template>
