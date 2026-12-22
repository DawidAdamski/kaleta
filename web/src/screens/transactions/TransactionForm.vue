<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * A stand-in for the add and edit form, with its props and events, until the form of
 * lane B takes its place. Open while it is mounted; it says nothing and closes.
 */
import { ref } from 'vue';

defineProps<{ transactionId?: number; plannedKey?: string }>();
const emit = defineEmits<{ saved: [ids: number[]]; closed: [] }>();
const open = ref(true);
</script>

<template>
  <q-dialog v-model="open" data-transaction-form @hide="emit('closed')">
    <q-card class="spa-side-card" />
  </q-dialog>
</template>
