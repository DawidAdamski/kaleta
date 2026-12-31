<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Settings → Data: exchange rates, backups and clearing, example data. Deleting the
 * account stays on NiceGUI's Household tab until wave B ports it.
 *
 * Clearing or seeding changes what the other cards show, so they are drawn again.
 */
import { ref } from 'vue';
import BackupCard from './BackupCard.vue';
import ExampleDataCard from './ExampleDataCard.vue';
import RatesCard from './RatesCard.vue';

const drawn = ref(0);
</script>

<template>
  <div class="data-panel">
    <rates-card :key="`rates-${drawn}`" />
    <backup-card @cleared="drawn += 1" />
    <example-data-card :key="`seed-${drawn}`" @seeded="drawn += 1" />
  </div>
</template>

<style scoped>
.data-panel {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
</style>
