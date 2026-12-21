<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** In a table row: opens what is under it, and says whether it is open. */
defineProps<{ label: string; open: boolean }>();
</script>

<template>
  <q-btn
    flat
    dense
    no-caps
    class="spa-text-cell"
    :label="label"
    :icon-right="open ? 'expand_less' : 'expand_more'"
    :aria-expanded="open"
  />
</template>
