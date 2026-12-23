<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The Plan tab's years (artboard `2c`), on the page's title row where the artboard
 * draws them: the latest year ticked is the one planned, the earlier ones add their
 * spending under it as reference lines. One year always stays ticked.
 */
import { t } from '../../i18n';

defineProps<{ chips: readonly number[] }>();
/** The years ticked, oldest first; the page keeps them (`BudgetsScreen`). */
const years = defineModel<number[]>('years', { required: true });

function toggle(chip: number): void {
  const on = years.value.includes(chip);
  if (on && years.value.length === 1) return;
  years.value = on
    ? years.value.filter((one) => one !== chip)
    : [...years.value, chip].sort((a, b) => a - b);
}
</script>

<template>
  <div class="plan-years" data-plan-years>
    <span class="k-plan-years-label">{{ t('budget_plan.years_label') }}</span>
    <div class="plan-chips">
      <q-btn
        v-for="chip in chips"
        :key="chip"
        flat
        dense
        no-caps
        :label="String(chip)"
        :aria-pressed="years.includes(chip)"
        :class="years.includes(chip) ? 'k-year-chip k-year-chip--on' : 'k-year-chip'"
        @click="toggle(chip)"
      />
    </div>
  </div>
</template>

<style scoped>
.plan-years {
  display: flex;
  align-items: center;
  gap: 14px;
}
.plan-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
</style>
