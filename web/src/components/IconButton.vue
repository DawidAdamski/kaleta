<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** A button with a picture and no words, so its name is not optional. */
const { tooltip = true } = defineProps<{ icon: string; name: string; tooltip?: boolean }>();
</script>

<template>
  <q-btn flat round dense :icon="icon" :aria-label="name">
    <slot />
    <q-tooltip v-if="tooltip">{{ name }}</q-tooltip>
  </q-btn>
</template>
