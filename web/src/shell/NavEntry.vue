<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { useQuasar } from 'quasar';
import { computed } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { t } from '../i18n';
import { isPorted } from '../router';
import { useShellStore } from '../stores/shell';
import { isActive, type Destination } from './navigation';

const props = defineProps<{ entry: Destination; pinned?: boolean; newTab?: boolean }>();
const route = useRoute();
const router = useRouter();
const active = computed(() => isActive(props.entry.path, route.path));
const $q = useQuasar();
const shell = useShellStore();

/**
 * The overlay drawer closes when the route changes. The entry of the page one is on
 * changes none, so it closes the overlay itself (the drawer's breakpoint is 767px).
 */
function closeOverlay(): void {
  if (active.value && $q.screen.width < 768) shell.drawerOpen = false;
}

const link = computed(() => {
  if (props.newTab) return { href: props.entry.path, target: '_blank', rel: 'noopener' };
  return isPorted(router, props.entry.path) ? { to: props.entry.path } : { href: props.entry.path };
});
</script>

<template>
  <!-- The name is on the link itself: the 64px rail hides the label. -->
  <q-item
    v-bind="link"
    class="k-nav-item spa-nav-item"
    :class="{ 'k-nav-item--pinned': pinned, 'k-nav-item--active': active }"
    :aria-label="t(entry.labelKey)"
    :aria-current="active ? 'page' : undefined"
    @click="closeOverlay"
  >
    <q-item-section avatar><q-icon :name="entry.icon" /></q-item-section>
    <q-item-section>
      <q-item-label>{{ t(entry.labelKey) }}</q-item-label>
    </q-item-section>
  </q-item>
</template>
