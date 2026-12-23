<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * What steers the open tab, on the tab row itself (artboard `2b`): a named range on
 * Overview; the month and year on Realization and Plan (one selector steers both,
 * KAL-BUD-020), and the grouping on Realization.
 */
import { computed } from 'vue';
import type { components } from '../../generated/api';
import { t, type MessageKey } from '../../i18n';
import { dateText, monthName, MONTHS } from './budgetText';

export type RangeKey = components['schemas']['BudgetRange'];
export type Grouping = 'flat' | 'by_parent';

const props = defineProps<{
  tab: 'overview' | 'realization' | 'plan';
  years: readonly number[];
  summary: components['schemas']['BudgetSummaryResponse'] | null;
}>();
const year = defineModel<number>('year', { required: true });
const month = defineModel<number>('month', { required: true });
const grouping = defineModel<Grouping>('grouping', { required: true });
const rangeKey = defineModel<RangeKey>('rangeKey', { required: true });

const RANGES: readonly RangeKey[] = [
  'this_month',
  'last_month',
  'this_quarter',
  'last_quarter',
  'this_year',
  'last_year',
  'last_30_days',
  'last_60_days',
  'last_90_days',
  'last_5_years',
];
const rangeOptions = RANGES.map((key) => ({
  value: key,
  label: t(`budgets.${key}` as MessageKey),
}));
const monthOptions = MONTHS.map((value) => ({ value, label: monthName(value) }));
const yearOptions = computed(() => props.years.map((value) => ({ value, label: String(value) })));
const groupOptions = [
  { value: 'flat', label: t('budgets.realization.group_flat') },
  { value: 'by_parent', label: t('budgets.realization.group_by_parent') },
];

/** "01 Dec 2026 – 31 Dec 2026", for the range the summary was read for. */
const rangeText = computed(() =>
  props.summary === null ? '' : `${dateText(props.summary.start)} – ${dateText(props.summary.end)}`,
);
</script>

<template>
  <div class="tab-controls">
    <template v-if="tab === 'overview'">
      <q-select
        v-model="rangeKey"
        :options="rangeOptions"
        emit-value
        map-options
        dense
        options-dense
        borderless
        dropdown-icon="expand_more"
        class="k-select-pill k-select-pill--square tab-range"
        :aria-label="t('budgets.period')"
      />
      <span class="k-muted spa-text-body">{{ rangeText }}</span>
    </template>
    <template v-else>
      <!-- On Plan too, though artboard `2c` has none here: KAL-BUD-020 has one month and
           year selector steer Realization and Plan both, and show the same month and year
           after a switch of tab. The Plan tab's chips and copy row act on top of it. -->
      <q-select
        v-model="month"
        :options="monthOptions"
        emit-value
        map-options
        dense
        options-dense
        borderless
        dropdown-icon="expand_more"
        class="k-select-pill k-select-pill--square k-select-pill--fit"
        :aria-label="t('common.month')"
        data-period-month
      />
      <q-select
        v-model="year"
        :options="yearOptions"
        emit-value
        map-options
        dense
        options-dense
        borderless
        dropdown-icon="expand_more"
        class="k-select-pill k-select-pill--square k-select-pill--fit k-mono"
        :aria-label="t('common.year')"
        data-period-year
      />
      <!-- Grouping is a Realization question; the plan grid indents children itself. -->
      <q-btn-toggle
        v-if="tab === 'realization'"
        v-model="grouping"
        :options="groupOptions"
        dense
        unelevated
        no-caps
        toggle-text-color="info"
        class="k-segment"
      />
    </template>
  </div>
</template>

<style scoped>
.tab-controls {
  display: flex;
  align-items: center;
  gap: 8px;
  padding-bottom: 8px;
  flex-wrap: wrap;
}
.tab-range {
  width: 176px;
}
</style>
