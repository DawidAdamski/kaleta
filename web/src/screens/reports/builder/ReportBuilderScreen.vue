<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The report builder (artboard `3e`): the rail of fields and saved reports, the
 * query as a sentence, and the answer of its last run.
 *
 * The query being edited and the answer are kept apart: an edit asks the API what
 * the query becomes and allows (`POST /reports/builder/options`) and shows it in
 * the sentence; only Run (`POST /reports/builder/run`) changes the answer, which
 * keeps the query that ran. Opening a saved report runs it at once.
 */
import { Notify } from 'quasar';
import { computed, nextTick, onMounted, ref, shallowRef } from 'vue';
import { api } from '../../../api/client';
import { useAnswer, useList } from '../../../api/list';
import { useFieldErrors } from '../../../components/fieldErrors';
import type { components } from '../../../generated/api';
import { t, tPlural } from '../../../i18n';
import { countText } from '../../../money';
import { useSessionStore } from '../../../stores/session';
import { csvHref, type CsvFile } from '../csv';
import BuilderRail from './BuilderRail.vue';
import BuilderResult from './BuilderResult.vue';
import {
  derivedHeaders,
  derivedTexts,
  dimensionText,
  labelText,
  metricHeader,
  NEW_QUERY,
  type Config,
  type Options,
  type RunAnswer,
} from './builderText';
import QuerySentence, { type SentenceField } from './QuerySentence.vue';
import SaveReportDialog from './SaveReportDialog.vue';

type Saved = components['schemas']['SavedReportResponse'];

const SENTENCE_FIELDS: readonly SentenceField[] = [
  'transaction_types',
  'series',
  'top_n',
  'date_from',
  'date_to',
];
/** The parts of a query that change its answer; the chart only draws it. */
const ANSWER_KEYS = [
  'dimension',
  'series',
  'metric',
  'transaction_types',
  'date_preset',
  'date_from',
  'date_to',
  'account_ids',
  'category_ids',
  'top_n',
  'columns',
  'window',
] as const;

const session = useSessionStore();
const currency = computed(() => session.session?.currency ?? '');

const saved = useList(() => api.GET('/api/v1/reports/saved'));
const accountList = useList(() => api.GET('/api/v1/accounts/'));
const categoryList = useList(() =>
  api.GET('/api/v1/categories/options', { params: { query: { type: 'expense' } } }),
);
const ledger = useAnswer(() =>
  api.GET('/api/v1/transactions/', { params: { query: { page_size: 1 } } }),
);

const accounts = computed(() =>
  (accountList.items.value ?? []).map((account) => ({ value: account.id, label: account.name })),
);
const categories = computed(() =>
  (categoryList.items.value ?? []).map((category) => ({
    value: category.id,
    label: category.label,
  })),
);

/** The query in the sentence, and the last one the API accepted. */
const query = ref<Config>({ ...NEW_QUERY });
let accepted: Config = { ...NEW_QUERY };
const options = shallowRef<Options | null>(null);
const answer = shallowRef<RunAnswer | null>(null);
const running = ref(false);
/** The saved report in hand: its id, for names need not be unique. */
const inHand = ref<{ id: number; name: string } | null>(null);
const saveOpen = ref(false);
const deleting = new Set<number>();

const sentenceOpen = ref(true);
const { clear, errorProps } = useFieldErrors(SENTENCE_FIELDS, sentenceOpen);

/** The report in hand, and what it is drawn from: the ledger, then what the last run took in. */
const eyebrow = computed(() => {
  const which = inHand.value?.name ?? t('reports.unsaved');
  const ran = answer.value?.transactions;
  if (ran !== undefined) {
    return `${which} · ${tPlural('reports.eyebrow_in_scope', ran, { count: countText(ran) })}`;
  }
  const total = ledger.value.value?.total;
  if (total === undefined) return which;
  return `${which} · ${tPlural('reports.eyebrow_scope', total, { count: countText(total) })}`;
});

const stale = computed(() => {
  const ran = answer.value?.config;
  if (ran === undefined) return false;
  return ANSWER_KEYS.some(
    (key) => JSON.stringify(ran[key] ?? null) !== JSON.stringify(query.value[key] ?? null),
  );
});

/** The chart picked, when the query that ran allows it; otherwise the one it ran with. */
const chart = computed(() => {
  const ran = answer.value;
  if (ran === null) return query.value.chart_type;
  const picked = ran.options.charts.find((each) => each.chart_type === query.value.chart_type);
  return picked?.available === true ? query.value.chart_type : ran.config.chart_type;
});

let asked = 0;

/**
 * Change the query. The sentence reads the change at once; the API's answer
 * then puts what the query becomes, or a refusal at its part, which takes it back.
 */
async function edit(change: Partial<Config>): Promise<boolean> {
  asked += 1;
  const mine = asked;
  clear();
  const draft = { ...query.value, ...change };
  query.value = draft;
  const { data } = await api.POST('/api/v1/reports/builder/options', { body: draft });
  if (mine !== asked) return data !== undefined;
  if (data === undefined) {
    query.value = accepted;
    return false;
  }
  accepted = data.config;
  query.value = data.config;
  options.value = data.options;
  return true;
}

let runs = 0;

async function run(config: Config = query.value): Promise<void> {
  runs += 1;
  const mine = runs;
  running.value = true;
  const { data } = await api.POST('/api/v1/reports/builder/run', { body: config });
  if (mine !== runs) return;
  running.value = false;
  if (data !== undefined) answer.value = data;
}

async function openSaved(report: Saved): Promise<void> {
  inHand.value = { id: report.id, name: report.name };
  clear();
  asked += 1;
  accepted = report.config;
  query.value = report.config;
  await Promise.all([edit({}), run(report.config)]);
}

async function deleteSaved(report: Saved, focus: string): Promise<void> {
  // Once: the button is still there for the second half of a double click.
  if (deleting.has(report.id)) return;
  deleting.add(report.id);
  const { response } = await api.DELETE('/api/v1/reports/saved/{report_id}', {
    params: { path: { report_id: report.id } },
  });
  deleting.delete(report.id);
  // Gone either way: deleted now, or by another tab first, which the toast has said.
  if (response.ok) Notify.create({ type: 'positive', message: t('reports.deleted') });
  if (inHand.value?.id === report.id) inHand.value = null;
  await saved.reload();
  await nextTick();
  document.querySelector<HTMLElement>(focus)?.focus();
}

function onSaved(report: Saved): void {
  inHand.value = { id: report.id, name: report.name };
  Notify.create({ type: 'positive', message: t('reports.saved_ok') });
  void saved.reload();
}

/** The answer as a file: the rows as the page shows them, the amounts as the API sends them. */
const file = computed((): CsvFile | null => {
  const ran = answer.value;
  if (ran === null || ran.result.rows.length === 0) return null;
  const active = ran.options.active_columns;
  const headers = derivedHeaders(active, ran.config.window);
  const dimension = dimensionText(ran.config.dimension);
  if (ran.result.shape === 'rows') {
    return {
      name: 'report.csv',
      header: [dimension, metricHeader(ran.config.metric), ...headers],
      rows: ran.result.rows.map((row) => [
        labelText(row.label),
        row.value,
        ...derivedTexts(row, active),
      ]),
    };
  }
  const totals = ran.result.series_totals !== null;
  return {
    name: 'report.csv',
    header: [
      dimension,
      ...ran.result.series.map((label) => labelText(label)),
      ...(totals ? [t('reports.pivot_total')] : []),
    ],
    rows: ran.result.rows.map((row) => [
      labelText(row.label),
      ...row.cells.map((cell) => cell.value),
      ...(row.total === null ? [] : [row.total]),
    ]),
  };
});
const href = computed(() => (file.value === null ? undefined : csvHref(file.value)));

onMounted(() => void edit({}));
</script>

<template>
  <div class="builder-screen">
    <builder-rail
      :dimension="query.dimension"
      :metric="query.metric"
      :saved="saved.items.value"
      @dimension="(dimension) => edit({ dimension })"
      @metric="(metric) => edit({ metric })"
      @open="openSaved"
      @delete="deleteSaved"
    />
    <div class="builder-main">
      <div class="builder-head">
        <div class="builder-title">
          <div class="k-eyebrow k-page-eyebrow" data-page-eyebrow>{{ eyebrow }}</div>
          <h2 class="k-page-title spa-text-title">{{ t('reports.title') }}</h2>
        </div>
        <div class="builder-actions">
          <q-btn
            flat
            no-caps
            dense
            class="k-title-action builder-export"
            :label="t('reports_lib.export_csv')"
            :disable="file === null"
            :href="href"
            :download="file?.name"
          />
          <q-btn
            flat
            no-caps
            dense
            class="k-title-action k-title-action--ink builder-save"
            icon="bookmark_border"
            :label="t('reports.save')"
            @click="saveOpen = true"
          />
        </div>
      </div>

      <q-card flat class="k-surface k-card-wide builder-card">
        <query-sentence
          :query="query"
          :options="options"
          :accounts="accounts"
          :categories="categories"
          :running="running"
          :edit="edit"
          :error-props="errorProps"
          @run="run()"
        />
      </q-card>

      <q-card flat class="k-surface k-card-feature builder-card">
        <builder-result
          :run="answer"
          :chart="chart"
          :running="running"
          :stale="stale"
          :currency="currency"
        />
      </q-card>
    </div>

    <save-report-dialog
      v-model="saveOpen"
      :query="query"
      :name="inHand?.name ?? ''"
      @saved="onSaved"
    />
  </div>
</template>

<style scoped>
.builder-screen {
  display: flex;
  align-items: stretch;
  min-height: calc(100vh - 61px);
}
.builder-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 22px;
  padding: 32px 36px 40px;
}
.builder-head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
}
.builder-actions {
  display: flex;
  align-items: center;
  gap: 9px;
}
.builder-card {
  border-radius: 12px;
}
/* As tall as the artboard's pills: 9px above and below their words, and the paper
   one's 1px rule. */
.q-btn.builder-export {
  min-height: 35px;
  padding: 0 15px;
}
.q-btn.builder-save {
  min-height: 34px;
  border: 0;
}
@media (max-width: 767.98px) {
  .builder-screen {
    flex-direction: column;
    min-height: 0;
  }
  .builder-main {
    padding: 20px 20px 28px;
    gap: 20px;
  }
}
</style>

<style>
/* Artboard `3e`: the rail is a column against the drawer, not a card on the page,
   so the page has no padding of its own and is as wide as the window. */
.spa-page:has(.builder-screen) {
  max-width: none;
  padding: 0;
  gap: 0;
}
</style>
