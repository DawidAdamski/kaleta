<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { storeToRefs } from 'pinia';
import { onMounted, reactive, ref } from 'vue';
import { api } from '../api/client';
import { navGroups, navPinned } from '../generated/shared';
import { t } from '../i18n';
import { useShellStore } from '../stores/shell';
import NavEntry from './NavEntry.vue';

const { drawerOpen, drawerMini } = storeToRefs(useShellStore());
const closed = reactive(
  new Set<string>(navGroups.filter((g) => g.collapsed).map((g) => g.labelKey)),
);
const version = ref('');

function toggle(group: string): void {
  if (!closed.delete(group)) closed.add(group);
}

onMounted(async () => {
  const { data } = await api.GET('/api/v1/health');
  version.value = data?.version ? `v${data.version}` : '';
});
</script>

<template>
  <!-- Geometry of artboards 1c (236px) and 2a (64px), as in views/layout.py. The artboards
       draw the 1px rule outside those widths (no border-box), Quasar counts it in, so the
       rail is 1px narrower than drawn: kept equal to the NiceGUI pages' rail, which the
       same tests measure, until the last of them is ported (plan nicegui-removal). -->
  <q-drawer
    v-model="drawerOpen"
    class="k-drawer spa-drawer"
    show-if-above
    :width="236"
    :breakpoint="767"
    :mini="drawerMini"
    :mini-width="64"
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
</style>
