<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Last year's December in the slot left of January, its previous month: the twelve
 * columns of one year cannot hold it, and the Month column is empty on actual lines.
 */
import { computed } from 'vue';
import { t } from '../../i18n';
import { whole } from './budgetText';

const props = defineProps<{ amount: string | null | undefined; year: number }>();
const shown = computed(() => whole(props.amount));
/** `’25` for 2025: the year before the one planned. */
const before = computed(() => String((props.year - 1) % 100).padStart(2, '0'));
</script>

<template>
  <span v-if="shown === '—'" />
  <span v-else class="plan-cell k-mono plan-december" data-prev-december>
    {{ t('budget_plan.prev_december', { year: before, amount: shown }) }}
    <q-tooltip>{{ t('budget_plan.prev_december_hint', { year: year - 1 }) }}</q-tooltip>
  </span>
</template>

<style scoped>
.plan-december {
  white-space: nowrap;
}
</style>
