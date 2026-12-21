<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** A button with a picture and no words, so its name is not optional. */
defineProps<{ icon: string; name: string }>();
</script>

<template>
  <q-btn flat round dense :icon="icon" :aria-label="name">
    <slot />
    <q-tooltip>{{ name }}</q-tooltip>
  </q-btn>
</template>
