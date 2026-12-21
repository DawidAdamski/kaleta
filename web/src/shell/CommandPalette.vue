<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { computed, ref } from 'vue';
import { t } from '../i18n';
import { useShellStore } from '../stores/shell';
import AppLink from './AppLink.vue';
import { destinations, useOpenPage } from './navigation';

const shell = useShellStore();
const openPage = useOpenPage();
const query = ref('');
const needle = computed(() => query.value.trim().toLowerCase());
const matches = computed(() =>
  destinations.filter((entry) => t(entry.labelKey).toLowerCase().includes(needle.value)),
);

/** Enter on an empty field goes nowhere: everything matches it. */
async function openFirst(): Promise<void> {
  const [first] = matches.value;
  if (needle.value === '' || first === undefined) return;
  shell.paletteOpen = false;
  await openPage(first.path);
}
</script>

<template>
  <q-dialog v-model="shell.paletteOpen" @before-show="query = ''">
    <q-card class="k-palette spa-palette">
      <q-input
        v-model="query"
        autofocus
        borderless
        dense
        :placeholder="t('nav.palette_placeholder')"
        :aria-label="t('nav.palette_placeholder')"
        @keydown.enter="openFirst"
      />
      <div class="spa-palette-list">
        <app-link
          v-for="entry in matches"
          :key="entry.path"
          :path="entry.path"
          class="k-palette-row spa-row"
          :data-palette-row="entry.labelKey"
          @click="shell.paletteOpen = false"
        >
          <q-icon :name="entry.icon" size="1.1rem" class="k-muted" />
          <span>{{ t(entry.labelKey) }}</span>
        </app-link>
        <p v-if="matches.length === 0" class="k-muted">{{ t('nav.palette_empty') }}</p>
      </div>
    </q-card>
  </q-dialog>
</template>
