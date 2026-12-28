<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The period of a report: a month, a year or a range of days, whichever the report
 * offers. With more than one, a select picks the kind. A range is asked for only when
 * both days are whole dates; the API refuses one that ends before it starts or is too
 * long, and the refusal stands under the field it names (`errors`).
 */
import { computed } from 'vue';
import { t, type MessageKey } from '../../i18n';
import {
  MONTHS,
  isWholeDate,
  monthName,
  periodAs,
  type PeriodKind,
  type PeriodOptions,
  type ReportPeriod,
} from './period';

const props = defineProps<{
  kinds: readonly PeriodKind[];
  options: PeriodOptions;
  errorProps: (name: 'start' | 'end') => { error: true | null; errorMessage: string };
}>();
const period = defineModel<ReportPeriod>({ required: true });

const KIND_NAMES: Readonly<Record<PeriodKind, MessageKey>> = {
  month: 'reports_lib.period_month',
  year: 'reports_lib.period_year',
  range: 'reports_lib.period_range',
};
const kindOptions = computed(() =>
  props.kinds.map((value) => ({ value, label: t(KIND_NAMES[value]) })),
);
const yearOptions = computed(() =>
  props.options.years.map((value) => ({ value, label: String(value) })),
);
const monthOptions = MONTHS.map((value) => ({ value, label: monthName(value) }));

function setKind(kind: PeriodKind): void {
  period.value = periodAs(kind, period.value, props.options);
}

function setYear(year: number): void {
  if (period.value.kind !== 'range') period.value = { ...period.value, year };
}

function setMonth(month: number): void {
  if (period.value.kind === 'month') period.value = { ...period.value, month };
}

/** A cleared or half-typed day keeps the last range, and nothing is asked for. */
function setDay(which: 'start' | 'end', text: string | number | null): void {
  const value = String(text ?? '');
  if (period.value.kind !== 'range' || !isWholeDate(value)) return;
  period.value = { ...period.value, [which]: value };
}
</script>

<template>
  <div class="period-controls">
    <q-select
      v-if="kinds.length > 1"
      :model-value="period.kind"
      :options="kindOptions"
      emit-value
      map-options
      :label="t('reports_lib.period')"
      class="period-kind"
      @update:model-value="setKind"
    />
    <template v-if="period.kind !== 'range'">
      <q-select
        :model-value="period.year"
        :options="yearOptions"
        emit-value
        map-options
        :label="t('common.year')"
        class="period-year"
        @update:model-value="setYear"
      />
      <q-select
        v-if="period.kind === 'month'"
        :model-value="period.month"
        :options="monthOptions"
        emit-value
        map-options
        :label="t('common.month')"
        class="period-month"
        @update:model-value="setMonth"
      />
    </template>
    <template v-else>
      <q-input
        :model-value="period.start"
        type="date"
        stack-label
        :label="t('reports_lib.range_from')"
        v-bind="errorProps('start')"
        class="period-day"
        @update:model-value="(value) => setDay('start', value)"
      />
      <q-input
        :model-value="period.end"
        type="date"
        stack-label
        :label="t('reports_lib.range_to')"
        v-bind="errorProps('end')"
        class="period-day"
        @update:model-value="(value) => setDay('end', value)"
      />
    </template>
  </div>
</template>

<style scoped>
.period-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 12px;
}
.period-kind,
.period-month {
  width: 160px;
}
.period-year {
  width: 128px;
}
.period-day {
  width: 176px;
}
</style>
