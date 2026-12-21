<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** One entry of a payment that is in the ledger more than once. */
import { computed } from 'vue';
import type { components } from '../../generated/api';
import { shownAmount } from './amount';

const props = defineProps<{ entry: components['schemas']['DuplicateTransactionResponse'] }>();
const amount = computed(() => shownAmount(props.entry.amount));
</script>

<template>
  <div class="duplicate-date spa-text-small k-muted">{{ entry.date }}</div>
  <div class="duplicate-text spa-text-body">{{ entry.description || '—' }}</div>
  <div class="duplicate-amount spa-text-body k-amount" :class="amount.colour">
    {{ amount.text }}
  </div>
  <div class="duplicate-id spa-text-small k-muted">#{{ entry.id }}</div>
</template>

<style scoped>
.duplicate-date {
  width: 96px;
}
.duplicate-text {
  flex: 1 1 120px;
  overflow-wrap: anywhere;
}
.duplicate-amount {
  min-width: 96px;
  margin-left: auto;
  text-align: right;
}
.duplicate-id {
  width: 64px;
  text-align: right;
}
</style>
