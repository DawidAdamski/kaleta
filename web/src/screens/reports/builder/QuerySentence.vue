<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The query as a sentence you can click through (artboard `3e`): *Show Sum of amount
 * grouped by Category for expenses over this year, top 10.* Each part is the menu
 * that changes it; the measure, the grouping and the second dimension also take a
 * field dragged from the rail. Under a rule: the chart, the two list filters and Run.
 *
 * Every change goes through `edit`, which asks the API what the query becomes and
 * allows (`POST /reports/builder/options`). A refusal stands at its part of the
 * sentence and changes nothing.
 */
import { computed, ref, useId, watch } from 'vue';
import { t, tPlural, translated } from '../../../i18n';
import {
  CHARTS,
  COLUMNS,
  DIMENSIONS,
  METRICS,
  PRESETS,
  TOP_N_CHOICES,
  TYPES,
  WINDOWS,
  chartText,
  columnText,
  columnsText,
  dimensionText,
  metricText,
  periodText,
  presetText,
  topNText,
  typeText,
  typesText,
  type ChartType,
  type Column,
  type Config,
  type Dimension,
  type Metric,
  type Options,
  type TypeName,
} from './builderText';
import ListFilter, { type Choice } from './ListFilter.vue';
import SentenceSlot from './SentenceSlot.vue';

/** The parts of the query a refusal can name. */
export type SentenceField = 'transaction_types' | 'series' | 'top_n' | 'date_from' | 'date_to';

const props = defineProps<{
  query: Config;
  options: Options | null;
  accounts: readonly Choice[];
  categories: readonly Choice[];
  running: boolean;
  edit: (change: Partial<Config>) => Promise<boolean>;
  errorProps: (name: SentenceField) => { error: true | null; errorMessage: string };
}>();
const emit = defineEmits<{ run: [] }>();

/**
 * Where the two optional parts stand while unused: beside the filters, as offers
 * to add a clause. Used, they move into the sentence they then belong to, so the
 * sentence of a new report fits on its line as the artboard draws it.
 */
const addsId = useId();
const adds = `[data-sentence-adds="${addsId}"]`;

const TYPE_ICONS: Readonly<Record<TypeName, string>> = {
  expense: 'trending_down',
  income: 'trending_up',
  transfer: 'swap_horiz',
};

const types = computed(() => props.query.transaction_types ?? []);
const picked = computed(() => props.query.columns ?? []);
const active = computed(() => props.options?.active_columns ?? []);
const topNApplies = computed(() => props.options?.top_n_applies ?? true);
const topNField = ref<number | null>(props.query.top_n);
watch(
  () => props.query.top_n,
  (value) => (topNField.value = value),
);

/** The one refusal of the sentence, said under it. */
const refusal = computed(() =>
  (['transaction_types', 'series', 'top_n', 'date_from', 'date_to'] as const)
    .map((field) => props.errorProps(field).errorMessage)
    .find((message) => message !== ''),
);

function invalid(field: SentenceField): boolean {
  return props.errorProps(field).error === true;
}

function chartOption(chart: ChartType) {
  return props.options?.charts.find((each) => each.chart_type === chart);
}

function chartName(chart: ChartType): string {
  const reason = chartOption(chart)?.reason_key;
  return reason ? (translated(reason) ?? reason) : chartText(chart);
}

function columnReason(column: Column): string | null {
  const option = props.options?.columns.find((each) => each.column === column);
  return option?.available === false && option.reason_key
    ? (translated(option.reason_key) ?? option.reason_key)
    : null;
}

function toggleType(type: TypeName): void {
  void props.edit({
    transaction_types: types.value.includes(type)
      ? types.value.filter((each) => each !== type)
      : [...types.value, type],
  });
}

function toggleColumn(column: Column): void {
  void props.edit({
    columns: picked.value.includes(column)
      ? picked.value.filter((each) => each !== column)
      : [...picked.value, column],
  });
}

/** Any number from the field, as typed: the API says when it is out of range. */
async function applyTopN(close: () => void): Promise<void> {
  if (topNField.value === null) return;
  if (await props.edit({ top_n: Math.trunc(Number(topNField.value)) })) close();
}

function dropDimension(key: string): void {
  const dimension = DIMENSIONS.find((each) => each === key);
  if (dimension !== undefined) void props.edit({ dimension });
}

function dropSeries(key: string): void {
  const series = DIMENSIONS.find((each) => each === key);
  // The grouping in hand is not its own second dimension; the old page refused it too.
  if (series !== undefined && series !== props.query.dimension) void props.edit({ series });
}

function dropMetric(key: string): void {
  const metric = METRICS.find((each) => each === key);
  if (metric !== undefined) void props.edit({ metric });
}

function setDimension(dimension: Dimension): void {
  void props.edit({ dimension });
}

function setMetric(metric: Metric): void {
  void props.edit({ metric });
}
</script>

<template>
  <div class="sentence">
    <div class="k-sentence sentence-line" data-sentence>
      <span>{{ t('reports.sentence_show') }}</span>
      <sentence-slot
        data-slot="metric"
        :text="metricText(query.metric)"
        accepts="metric"
        @drop="dropMetric"
      >
        <template #default="{ close }">
          <q-list dense>
            <q-item
              v-for="metric in METRICS"
              :key="metric"
              clickable
              @click="(setMetric(metric), close())"
            >
              <q-item-section>{{ metricText(metric) }}</q-item-section>
            </q-item>
          </q-list>
        </template>
      </sentence-slot>

      <span>{{ t('reports.sentence_grouped_by') }}</span>
      <sentence-slot
        data-slot="dimension"
        :text="dimensionText(query.dimension)"
        accepts="dimension"
        @drop="dropDimension"
      >
        <template #default="{ close }">
          <q-list dense>
            <q-item
              v-for="dimension in DIMENSIONS"
              :key="dimension"
              clickable
              @click="(setDimension(dimension), close())"
            >
              <q-item-section>{{ dimensionText(dimension) }}</q-item-section>
            </q-item>
          </q-list>
        </template>
      </sentence-slot>

      <span v-if="query.series">{{ t('reports.series_by') }}</span>
      <teleport defer :to="adds" :disabled="!!query.series">
        <sentence-slot
          data-slot="series"
          :text="query.series ? dimensionText(query.series) : t('reports.series_none')"
          :empty="!query.series"
          :invalid="invalid('series')"
          accepts="dimension"
          @drop="dropSeries"
        >
          <template #default="{ close }">
            <q-list dense>
              <q-item clickable @click="(edit({ series: null }), close())">
                <q-item-section>{{ t('common.none') }}</q-item-section>
              </q-item>
              <q-separator />
              <template v-for="dimension in DIMENSIONS" :key="dimension">
                <q-item
                  v-if="dimension !== query.dimension"
                  clickable
                  @click="(edit({ series: dimension }), close())"
                >
                  <q-item-section>{{ dimensionText(dimension) }}</q-item-section>
                </q-item>
              </template>
            </q-list>
          </template>
        </sentence-slot>
      </teleport>

      <span>{{ t('reports.sentence_for') }}</span>
      <sentence-slot
        data-slot="types"
        :text="typesText(types)"
        :invalid="invalid('transaction_types')"
      >
        <q-list dense>
          <q-item v-for="type in TYPES" :key="type" clickable @click="toggleType(type)">
            <q-item-section side>
              <q-icon :name="types.includes(type) ? 'check' : TYPE_ICONS[type]" size="16px" />
            </q-item-section>
            <q-item-section>{{ typeText(type) }}</q-item-section>
          </q-item>
        </q-list>
      </sentence-slot>

      <span>{{ t('reports.sentence_over') }}</span>
      <sentence-slot
        data-slot="period"
        :text="periodText(query)"
        :invalid="invalid('date_from') || invalid('date_to')"
      >
        <template #default="{ close }">
          <q-list dense>
            <q-item
              v-for="preset in PRESETS"
              :key="preset"
              clickable
              @click="(edit({ date_preset: preset }), close())"
            >
              <q-item-section>{{ presetText(preset) }}</q-item-section>
            </q-item>
          </q-list>
        </template>
      </sentence-slot>

      <span>{{ t('reports.sentence_top') }}</span>
      <sentence-slot
        data-slot="top_n"
        :text="topNText(query.top_n, topNApplies)"
        :disabled="!topNApplies"
        :invalid="invalid('top_n')"
        class="k-slot--figure"
      >
        <template #default="{ close }">
          <q-list dense>
            <q-item
              v-for="count in TOP_N_CHOICES"
              :key="count"
              clickable
              @click="(edit({ top_n: count }), close())"
            >
              <q-item-section>{{
                count ? String(count) : t('reports.sentence_no_limit')
              }}</q-item-section>
            </q-item>
            <q-separator />
          </q-list>
          <!-- The quick values are the common ones: any number may be typed, and the
               API says when it is more than the report keeps. -->
          <div class="sentence-top-field">
            <q-input
              v-model.number="topNField"
              type="number"
              dense
              outlined
              :label="t('reports.top_n')"
              v-bind="errorProps('top_n')"
              @keydown.enter.prevent="applyTopN(close)"
            />
          </div>
        </template>
      </sentence-slot>

      <span v-if="active.length">{{ t('reports.sentence_with_columns') }}</span>
      <teleport defer :to="adds" :disabled="active.length > 0">
        <sentence-slot
          data-slot="columns"
          :text="active.length ? columnsText(active, query.window) : t('reports.columns_none')"
          :empty="!active.length"
        >
          <q-list dense>
            <q-item
              v-for="column in COLUMNS"
              :key="column"
              clickable
              :disable="columnReason(column) !== null"
              @click="toggleColumn(column)"
            >
              <q-item-section side>
                <q-icon
                  :name="active.includes(column) ? 'check_box' : 'check_box_outline_blank'"
                  size="16px"
                />
              </q-item-section>
              <q-item-section>
                <q-item-label>{{ columnText(column, query.window) }}</q-item-label>
                <q-item-label v-if="columnReason(column)" caption>
                  {{ columnReason(column) }}
                </q-item-label>
              </q-item-section>
            </q-item>
          </q-list>
          <q-separator />
          <div class="sentence-window">
            <span class="k-muted spa-text-small">{{ t('reports.window_label') }}</span>
            <q-btn-toggle
              :model-value="query.window"
              dense
              no-caps
              flat
              :options="
                WINDOWS.map((size) => ({
                  value: size,
                  label: t('reports.window_months', { count: size }),
                }))
              "
              @update:model-value="(window: Config['window']) => edit({ window })"
            />
          </div>
        </sentence-slot>
      </teleport>

      <span v-if="t('reports.sentence_end')">{{ t('reports.sentence_end') }}</span>
    </div>

    <div v-if="refusal" class="sentence-refusal spa-text-small" role="alert">
      {{ refusal }}
    </div>

    <div v-if="query.date_preset === 'custom'" class="sentence-dates">
      <q-input
        :model-value="query.date_from ?? ''"
        type="date"
        dense
        stack-label
        :label="t('transactions.date_from')"
        v-bind="errorProps('date_from')"
        @update:model-value="(value) => edit({ date_from: value ? String(value) : null })"
      />
      <q-input
        :model-value="query.date_to ?? ''"
        type="date"
        dense
        stack-label
        :label="t('transactions.date_to')"
        v-bind="errorProps('date_to')"
        @update:model-value="(value) => edit({ date_to: value ? String(value) : null })"
      />
    </div>

    <div class="k-sentence-foot sentence-foot">
      <span class="k-rail-eyebrow">{{ t('reports.chart_eyebrow') }}</span>
      <div class="sentence-charts">
        <q-btn
          v-for="chart in CHARTS"
          :key="chart.type"
          flat
          dense
          no-caps
          class="k-chart-pick"
          :class="{ 'k-chart-pick--on': query.chart_type === chart.type }"
          :aria-label="chartName(chart.type)"
          :aria-pressed="query.chart_type === chart.type ? 'true' : 'false'"
          :disable="chartOption(chart.type)?.available === false"
          @click="edit({ chart_type: chart.type })"
        >
          <q-icon :name="chart.icon" size="18px" />
          <q-tooltip>{{ chartName(chart.type) }}</q-tooltip>
        </q-btn>
      </div>
      <span class="sentence-divider" />
      <list-filter
        v-if="accounts.length"
        :empty="t('reports.filter_accounts')"
        :chosen="tPlural('reports.n_accounts', query.account_ids?.length ?? 0)"
        :choices="accounts"
        :picked="query.account_ids ?? []"
        @change="(ids) => edit({ account_ids: ids })"
      />
      <list-filter
        v-if="categories.length"
        :empty="t('reports.filter_categories')"
        :chosen="tPlural('reports.n_categories', query.category_ids?.length ?? 0)"
        :choices="categories"
        :picked="query.category_ids ?? []"
        @change="(ids) => edit({ category_ids: ids })"
      />
      <span class="sentence-adds" :data-sentence-adds="addsId" />
      <q-btn
        flat
        no-caps
        dense
        class="k-title-action k-title-action--ink sentence-run"
        icon="play_arrow"
        :label="t('reports.run')"
        :loading="running"
        @click="emit('run')"
      />
    </div>
  </div>
</template>

<style scoped>
.sentence-line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  /* The artboard's 9px between every word and part. */
  gap: 9px;
}
.sentence-refusal {
  margin-top: 10px;
  color: var(--k-error-ink);
}
.sentence-dates {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 12px;
}
.sentence-foot {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 14px;
}
.sentence-charts {
  display: flex;
  gap: 5px;
}
.sentence-divider {
  width: 1px;
  height: 22px;
  background: var(--k-border);
}
.sentence-adds {
  display: contents;
}
.sentence-run {
  margin-left: auto;
}
.sentence-top-field {
  padding: 8px 12px 12px;
  width: 200px;
}
.sentence-window {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
}
</style>
