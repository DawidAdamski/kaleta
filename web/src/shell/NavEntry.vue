<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { computed } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { t } from '../i18n';
import { isPorted } from '../router';
import { isActive, type Destination } from './navigation';

const props = defineProps<{ entry: Destination; pinned?: boolean }>();
const route = useRoute();
const router = useRouter();
const active = computed(() => isActive(props.entry.path, route.path));
const link = computed(() =>
  isPorted(router, props.entry.path) ? { to: props.entry.path } : { href: props.entry.path },
);
</script>

<template>
  <!-- The name is on the link itself: the 64px rail hides the label. -->
  <q-item
    v-bind="link"
    class="k-nav-item spa-nav-item"
    :class="{ 'k-nav-item--pinned': pinned, 'k-nav-item--active': active }"
    :aria-label="t(entry.labelKey)"
    :aria-current="active ? 'page' : undefined"
  >
    <q-item-section avatar><q-icon :name="entry.icon" /></q-item-section>
    <q-item-section>
      <q-item-label>{{ t(entry.labelKey) }}</q-item-label>
    </q-item-section>
  </q-item>
</template>
