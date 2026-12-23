<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Last year's December in the slot left of January, its previous month: the twelve
 * columns of one year cannot hold it (KAL-BUD comparisons: January's row shows last
 * December's spending). Artboard `2c` leaves the Month column empty on actual lines,
 * and at 62px it holds one figure, so only the amount shows; which month it is, the
 * tooltip says, and a screen reader hears it before the amount.
 */
import { computed } from 'vue';
import { t } from '../../i18n';
import { whole } from './budgetText';

const props = defineProps<{ amount: string | null | undefined; year: number }>();
const shown = computed(() => whole(props.amount));
/** `’25` for 2025: the year before the one planned. */
const before = computed(() => String((props.year - 1) % 100).padStart(2, '0'));
/** "Dec ’25": the translated line without its amount, which comes last in both languages. */
const month = computed(() =>
  t('budget_plan.prev_december', { year: before.value, amount: '' }).trim(),
);
</script>

<template>
  <span v-if="shown === '—'" />
  <span v-else class="plan-cell k-mono plan-december" data-prev-december>
    <span class="plan-december-month">{{ `${month} ` }}</span>{{ shown }}
    <q-tooltip>{{ t('budget_plan.prev_december_hint', { year: year - 1 }) }}</q-tooltip>
  </span>
</template>

<style scoped>
.plan-december {
  white-space: nowrap;
}
/* Heard, not seen: the column has room for the amount only. */
.plan-december-month {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}
</style>
