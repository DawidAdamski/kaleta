<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts" generic="Report">
/**
 * The frame every ready-made report stands in: its title and description, the period
 * controls, the report's own controls, then the report itself — or, in its place,
 * "Loading…", the empty state, a refusal at the period's field, or a failure with
 * "Try again" — and the export to CSV under it. It knows no report.
 *
 * How a report uses it (`IncomeStatementScreen.vue` is one):
 *
 *     <report-frame
 *       :title="t('reports_lib.income_statement')"
 *       :description="t('reports_lib.income_statement_desc')"
 *       :periods="['month']"           // or ['month', 'year', 'range'], or none
 *       :load="load"                   // (period) => api.GET(…): the report's one call
 *       :is-empty="(report) => …"      // optional: the empty state instead of the report
 *       :csv="(report) => ({ name, header, rows })"   // optional: the export button
 *     >
 *       <template #controls>…</template>              // optional: its own selects
 *       <template #default="{ report, currency }">
 *         <report-row>  <report-figure :label :value :icon :tone />  </report-row>
 *         <report-chart :title :name :build />        // EChart; `themed` gives the axes
 *         <report-row wide>  <report-table :title :columns :rows />  </report-row>
 *       </template>
 *     </report-frame>
 *
 * - `periods` lists the kinds the report offers, the first one is where it opens
 *   (`GET /reports/period` says which month, year or days). `load` gets the period
 *   (`null` with no periods) and turns it into its query (`monthQuery` for one month).
 *   A range has both days included; the endpoint refuses a bad one with `field`
 *   `start` or `end` (`check_report_range`), which shows under that field.
 * - `load` runs again whenever the period changes, and whenever `load` itself is a
 *   new function: give a `computed` one that reads the report's own controls. Only the
 *   answer to the last call is shown.
 * - Amounts are written with `moneyText(amount, currency)`; the frame hands down the
 *   member's currency. Nothing is added up in the page.
 */
import { computed, onMounted, ref, shallowRef, watch } from 'vue';
import { api } from '../../api/client';
import EmptyList from '../../components/EmptyList.vue';
import LoadFailed from '../../components/LoadFailed.vue';
import PageTitle from '../../components/PageTitle.vue';
import { useFieldErrors } from '../../components/fieldErrors';
import { t } from '../../i18n';
import { useSessionStore } from '../../stores/session';
import { csvHref, type CsvFile } from './csv';
import PeriodControls from './PeriodControls.vue';
import { firstPeriod, type PeriodKind, type PeriodOptions, type ReportPeriod } from './period';

interface Answer<Value> {
  readonly data?: Value | undefined;
  readonly error?: unknown;
}

const props = withDefaults(
  defineProps<{
    title: string;
    description: string;
    periods?: readonly PeriodKind[];
    load: (period: ReportPeriod | null) => Promise<Answer<Report>>;
    isEmpty?: ((report: Report) => boolean) | undefined;
    csv?: ((report: Report) => CsvFile) | undefined;
  }>(),
  { periods: () => [], isEmpty: undefined, csv: undefined },
);
defineSlots<{
  controls?: () => unknown;
  default: (scope: { report: Report; currency: string }) => unknown;
}>();

const options = shallowRef<PeriodOptions | null>(null);
const period = shallowRef<ReportPeriod | null>(null);
const report = shallowRef<Report | null>(null);
const state = ref<'loading' | 'shown' | 'empty' | 'refused' | 'failed'>('loading');

const rangeOpen = computed(() => period.value?.kind === 'range');
const PERIOD_FIELDS = ['start', 'end'] as const;
const { clear, errorProps } = useFieldErrors(PERIOD_FIELDS, rangeOpen);

const session = useSessionStore();
const currency = computed(() => session.session?.currency ?? '');
const file = computed(() =>
  report.value !== null && props.csv !== undefined ? props.csv(report.value) : null,
);
const href = computed(() => (file.value === null ? undefined : csvHref(file.value)));

/** The field an API refusal names, when it is one of the period's. */
function periodField(error: unknown): string | undefined {
  if (typeof error !== 'object' || error === null || !('error' in error)) return undefined;
  const body: unknown = error.error;
  if (typeof body !== 'object' || body === null || !('field' in body)) return undefined;
  return PERIOD_FIELDS.find((name) => name === body.field);
}

let latest = 0;

async function show(): Promise<void> {
  latest += 1;
  const mine = latest;
  clear();
  state.value = 'loading';
  const { data, error } = await props.load(period.value);
  if (mine !== latest) return;
  report.value = data ?? null;
  if (data === undefined) state.value = periodField(error) === undefined ? 'failed' : 'refused';
  else state.value = props.isEmpty?.(data) === true ? 'empty' : 'shown';
}

async function start(): Promise<void> {
  if (props.periods.length === 0) {
    await show();
    return;
  }
  state.value = 'loading';
  const { data } = await api.GET('/api/v1/reports/period');
  if (data === undefined) {
    state.value = 'failed';
    return;
  }
  options.value = data;
  const [first = 'month'] = props.periods;
  period.value = firstPeriod(first, data);
}

function retry(): void {
  void (options.value === null && props.periods.length > 0 ? start() : show());
}

watch([period, () => props.load], () => void show());
onMounted(() => void start());
</script>

<template>
  <div class="report-frame">
    <page-title :title="title" :subtitle="description" />
    <div class="report-controls">
      <period-controls
        v-if="options !== null && period !== null"
        v-model="period"
        :kinds="periods"
        :options="options"
        :error-props="errorProps"
      />
      <slot name="controls" />
    </div>
    <div v-if="state === 'loading'" class="k-muted spa-text-body">{{ t('common.loading') }}</div>
    <load-failed v-else-if="state === 'failed'" @retry="retry" />
    <empty-list
      v-else-if="state === 'empty'"
      icon="insights"
      :title="t('reports_lib.empty_title')"
      :hint="t('reports_lib.empty_hint')"
    />
    <template v-else-if="state === 'shown' && report !== null">
      <slot :report="report" :currency="currency" />
      <div v-if="file !== null" class="report-export">
        <q-btn
          outline
          class="k-accent-text"
          icon="download"
          :label="t('reports_lib.export_csv')"
          :href="href"
          :download="file.name"
        />
      </div>
    </template>
  </div>
</template>

<style scoped>
.report-frame {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.report-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 12px;
}
.report-export {
  display: flex;
  justify-content: flex-end;
}
</style>
