<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The ledger (artboard `2a`): one page of `GET /ledger` at a time, filtered, grouped
 * into week or month bands and headed by the upcoming planned rows. The address bar
 * carries the filters, so links from other screens and a reload keep them.
 */
import { Notify } from 'quasar';
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { api } from '../../api/client';
import { useAnswer } from '../../api/list';
import ConfirmDialog from '../../components/ConfirmDialog.vue';
import LoadFailed from '../../components/LoadFailed.vue';
import type { components } from '../../generated/api';
import { t, tPlural } from '../../i18n';
import { countText } from '../../money';
import { useSessionStore } from '../../stores/session';
import BulkCategoryDialog from './BulkCategoryDialog.vue';
import LedgerFilters, { type Choice } from './LedgerFilters.vue';
import LedgerFoot from './LedgerFoot.vue';
import LedgerRow from './LedgerRow.vue';
import { bandLabel, netsText } from './ledgerText';
import {
  NO_FILTERS,
  parseQuery,
  queryOf,
  sameQuery,
  type LedgerDefaults,
  type LedgerQuery,
} from './ledgerQuery';
import PlannedDialog from './PlannedDialog.vue';
import SelectionBar from './SelectionBar.vue';
import TransactionForm from './TransactionForm.vue';

type Page = components['schemas']['LedgerPageResponse'];
type Row = components['schemas']['LedgerRow'];
type Group = components['schemas']['LedgerGroup'];
type CurrencyNet = components['schemas']['CurrencyNet'];

const session = useSessionStore().current();
const route = useRoute();
const router = useRouter();
const defaults: LedgerDefaults = {
  page_size: session.transactions_page_size,
  grouping: session.transactions_grouping,
};
const query = computed(() => parseQuery(route.query, defaults));

// ── What the filters offer ───────────────────────────────────────────────────
const accounts = useAnswer(() => api.GET('/api/v1/accounts/'));
const categories = useAnswer(() => api.GET('/api/v1/categories/options'));
const tags = useAnswer(() => api.GET('/api/v1/tags/'));
const members = useAnswer(() => api.GET('/api/v1/ledger/members'));

const accountChoices = computed<Choice[]>(() =>
  (accounts.value.value ?? []).map((one) => ({ value: one.id, label: one.name })),
);
const categoryChoices = computed<Choice[]>(() =>
  (categories.value.value ?? []).map((one) => ({ value: one.id, label: one.label })),
);
const tagChoices = computed<Choice[]>(() =>
  (tags.value.value ?? []).map((one) => ({ value: one.id, label: one.name })),
);
const household = computed(() => members.value.value?.is_household === true);
const memberChoices = computed<Choice[] | null>(() =>
  household.value
    ? (members.value.value?.members ?? []).map((one) => ({ value: one.id, label: one.name }))
    : null,
);
const memberNames = computed(
  () => new Map((members.value.value?.members ?? []).map((one) => [one.id, one.name])),
);

// ── The page ────────────────────────────────────────────────────────────────
const page = shallowRef<Page | null>(null);
const failed = ref(false);
let latest = 0;
/** The window's scroll offset to come back to once the page is drawn again. */
let returnTo: number | null = null;

async function load(): Promise<void> {
  latest += 1;
  const mine = latest;
  const wanted = query.value;
  const { data } = await api.GET('/api/v1/ledger', {
    params: {
      query: {
        account_ids: [...wanted.account_ids],
        category_ids: [...wanted.category_ids],
        tag_ids: [...wanted.tag_ids],
        user_ids: [...wanted.user_ids],
        type: [...wanted.types],
        ...(wanted.date_from === null ? {} : { date_from: wanted.date_from }),
        ...(wanted.date_to === null ? {} : { date_to: wanted.date_to }),
        ...(wanted.search === '' ? {} : { search: wanted.search }),
        page: wanted.page,
        page_size: wanted.page_size,
        grouping: wanted.grouping,
        week_start: session.week_start_mode,
        upcoming_days: session.transactions_upcoming_days,
      },
    },
  });
  // A search typed further, or another filter, asked again meanwhile: this answer is old.
  if (mine !== latest) return;
  failed.value = data === undefined;
  if (data === undefined) return;
  page.value = data;
  keepExisting();
  if (returnTo !== null) {
    const y = returnTo;
    returnTo = null;
    await nextTick();
    requestAnimationFrame(() => window.scrollTo(0, y));
  }
}

/** Again, where the reader is: the same page, the same scroll, the same ticks. */
async function reloadInPlace(): Promise<void> {
  returnTo = window.scrollY;
  await load();
}

watch(
  query,
  (now, before) => {
    if (before !== undefined && sameQuery(now, before)) return;
    selected.value = [];
    void load();
  },
  { immediate: false },
);
onMounted(load);

function change(changes: Partial<LedgerQuery>): void {
  // A new filter starts at the first page; a new page keeps the filters.
  const next = { ...query.value, page: 1, ...changes };
  void router.replace({ query: queryOf(next, defaults) });
}

const rows = computed(() => page.value?.rows ?? []);
const bands = computed(() => new Map((page.value?.groups ?? []).map((g) => [g.first_row, g])));
const grouping = computed(() => page.value?.grouping ?? 'none');
const recorded = computed(() => rows.value.filter((row) => row.id !== null));
const columns = computed(() => (household.value ? 10 : 9));

function band(index: number): Group | undefined {
  return grouping.value === 'none' ? undefined : bands.value.get(index);
}

function bandText(group: Group): string {
  return grouping.value === 'none' ? '' : bandLabel(group, grouping.value);
}

/** "1 284 movements · all accounts · PLN": the line over the title. */
const eyebrow = computed(() => {
  const total = page.value?.total ?? 0;
  const picked = query.value.account_ids.length;
  const scope = picked
    ? tPlural('transactions.eyebrow_n_accounts', picked)
    : t('transactions.eyebrow_all_accounts');
  const currencies = [...new Set((accounts.value.value ?? []).map((one) => one.currency))].sort();
  return [
    tPlural('transactions.eyebrow_movements', total, { count: countText(total) }),
    scope,
    (currencies.length ? currencies : ['PLN']).join(', '),
  ].join(' · ');
});

// ── Selection ───────────────────────────────────────────────────────────────
const selected = ref<number[]>([]);
const nets = shallowRef<readonly CurrencyNet[] | null>(null);
let netAsked = 0;

/** After a reload, only the ticked rows that are still on the page count. */
function keepExisting(): void {
  const here = new Set(recorded.value.map((row) => row.id));
  const kept = selected.value.filter((id) => here.has(id));
  if (kept.length !== selected.value.length) selected.value = kept;
}

const chosen = computed(() => {
  const ids = new Set(selected.value);
  return recorded.value.filter((row) => row.id !== null && ids.has(row.id));
});

/** The type of category the selection can take: one of income or expense, none split. */
const categoryType = computed<'income' | 'expense' | null>(() => {
  const types = new Set(chosen.value.map((row) => row.type));
  if (chosen.value.some((row) => row.splits.length > 0) || types.size !== 1) return null;
  const [only] = types;
  return only === 'income' || only === 'expense' ? only : null;
});

watch(
  selected,
  async (ids) => {
    netAsked += 1;
    const mine = netAsked;
    nets.value = null;
    if (ids.length === 0) return;
    const { data } = await api.POST('/api/v1/ledger/net', { body: { ids: [...ids] } });
    if (mine === netAsked && data !== undefined) nets.value = data.nets;
  },
  { deep: true },
);

function tick(row: Row, on: boolean): void {
  if (row.id === null) return;
  const id = row.id;
  selected.value = on ? [...selected.value, id] : selected.value.filter((one) => one !== id);
}

const allTicked = computed(() =>
  selected.value.length === 0
    ? false
    : selected.value.length === recorded.value.length
      ? true
      : null,
);
function tickAll(on: boolean | null): void {
  selected.value = on ? recorded.value.flatMap((row) => (row.id === null ? [] : [row.id])) : [];
}

async function pair(): Promise<void> {
  const [first, second] = selected.value;
  if (first === undefined || second === undefined || selected.value.length !== 2) return;
  const { response } = await api.POST('/api/v1/transfer-pairs/', {
    body: { transaction_ids: [first, second] },
  });
  if (response.ok) {
    Notify.create({ type: 'positive', message: t('transactions.marked_as_transfer') });
    selected.value = [];
  }
  await reloadInPlace();
}

const categoriseOpen = ref(false);
const deleteOpen = ref(false);

async function remove(): Promise<void> {
  const ids = [...selected.value];
  if (ids.length === 0) return;
  const { response } = await api.POST('/api/v1/transactions/bulk/delete', {
    body: { transaction_ids: ids },
  });
  if (response.ok) Notify.create({ type: 'positive', message: t('transactions.deleted') });
  // Also after a refusal: a row went meanwhile, and nothing was deleted.
  selected.value = [];
  await reloadInPlace();
}

// ── The form and the planned rows ───────────────────────────────────────────
/** What the form is open for; `null` while it is closed. */
const form = shallowRef<{ transactionId?: number; plannedKey?: string; split?: boolean } | null>(
  null,
);
/** A new key per opening: the form reads its props once, when it is mounted. */
let formKey = 0;
const plannedRow = shallowRef<Row | null>(null);
const plannedOpen = ref(false);

function openForm(what: { transactionId?: number; plannedKey?: string; split?: boolean }): void {
  formKey += 1;
  form.value = what;
}

async function saved(): Promise<void> {
  // An edit keeps the reader's place; a new row belongs at the top of the first page.
  if (form.value?.transactionId !== undefined) await reloadInPlace();
  else if (query.value.page !== 1) change({});
  else await load();
}

function openPlanned(row: Row): void {
  plannedRow.value = row;
  plannedOpen.value = true;
}

/**
 * `?new=1`, from the shell's Alt+N or a link of another screen: the form opens. The flag
 * leaves the address first, as a dialog closes when the route changes under it.
 */
watch(
  () => route.query.new,
  async (flag) => {
    if (flag !== '1') return;
    const rest = { ...route.query };
    delete rest.new;
    await router.replace({ query: rest });
    openForm({});
  },
  { immediate: true },
);

/** Whether a key goes to the page, not to a field, a dialog or a shortcut with a modifier. */
function forThePage(event: KeyboardEvent): boolean {
  if (event.altKey || event.ctrlKey || event.metaKey || form.value !== null) return false;
  return !(event.target instanceof HTMLElement && event.target.closest('input, textarea, select'));
}

/** PageUp and PageDown turn the pages, unless the keys are typing somewhere. */
function onKey(event: KeyboardEvent): void {
  const shown = page.value;
  if (shown === null || !forThePage(event)) return;
  const to = { PageDown: shown.page + 1, PageUp: shown.page - 1 }[event.key];
  if (to === undefined || to < 1 || to > shown.pages) return;
  event.preventDefault();
  change({ page: to });
}
onMounted(() => document.addEventListener('keydown', onKey));
onBeforeUnmount(() => document.removeEventListener('keydown', onKey));

const EXPORT = '/api/v1/transactions/export';
</script>

<template>
  <div class="ledger-screen">
    <div class="ledger-head">
      <div>
        <div class="k-eyebrow k-page-eyebrow" data-page-eyebrow>{{ eyebrow }}</div>
        <h2 class="k-page-title spa-text-title">{{ t('transactions.title') }}</h2>
      </div>
      <div class="ledger-actions">
        <q-btn
          flat
          no-caps
          dense
          class="k-title-action"
          icon="file_download"
          :href="EXPORT"
          download
          :label="t('transactions.export')"
        />
        <q-btn flat no-caps dense class="k-title-action k-title-action--ink" @click="openForm({})">
          <span class="ledger-new">
            <q-icon name="add" />
            <span>{{ t('transactions.add') }}</span>
            <span class="k-kbd">{{ t('transactions.add_shortcut') }}</span>
          </span>
        </q-btn>
      </div>
    </div>

    <ledger-filters
      :query="query"
      :accounts="accountChoices"
      :categories="categoryChoices"
      :tags="tagChoices"
      :members="memberChoices"
      @change="change"
      @clear="change(NO_FILTERS)"
    />

    <selection-bar
      v-if="selected.length > 0"
      :count="selected.length"
      :nets="nets"
      :categorisable="categoryType !== null"
      @pair="pair"
      @categorise="categoriseOpen = true"
      @delete="deleteOpen = true"
      @clear="selected = []"
    />

    <load-failed v-if="page === null && failed" @retry="load" />
    <div v-else-if="page !== null" class="k-ledger-card">
      <q-markup-table flat class="k-table ledger-table" separator="none">
        <thead>
          <tr>
            <th class="ledger-check text-left">
              <q-checkbox
                dense
                color="info"
                :disable="recorded.length === 0"
                :model-value="allTicked"
                :aria-label="t('transactions.select_all')"
                @update:model-value="tickAll"
              />
            </th>
            <th class="text-left col-date">{{ t('common.date') }}</th>
            <th class="text-left col-account">{{ t('common.account') }}</th>
            <th class="text-left col-description">{{ t('common.description') }}</th>
            <th class="text-left col-category">{{ t('common.category') }}</th>
            <th class="text-left col-type">{{ t('common.type') }}</th>
            <th class="text-right col-amount">{{ t('common.amount') }}</th>
            <th class="text-left col-tags">{{ t('transactions.tags') }}</th>
            <th v-if="household" class="text-left col-added">{{ t('transactions.added_by') }}</th>
            <th class="col-actions" />
          </tr>
        </thead>
        <tbody>
          <template v-for="(row, index) in rows" :key="row.id ?? row.planned?.key ?? index">
            <tr v-if="band(index)" class="ledger-band">
              <td :colspan="columns" class="k-sep-row">
                <!-- The theme's band type goes on this line: on the cell, the table's own
                     13.5px ink outranks it. -->
                <div class="k-sep-row ledger-band-line">
                  <span>{{ bandText(band(index)!) }}</span>
                  <span v-if="band(index)!.nets.length" class="k-mono k-muted">
                    {{ netsText(band(index)!.nets) }}
                    <q-tooltip>{{ t('transactions.group_net') }}</q-tooltip>
                  </span>
                </div>
              </td>
            </tr>
            <ledger-row
              :row="row"
              :selected="row.id !== null && selected.includes(row.id)"
              :added-by="
                household
                  ? row.user_id === null
                    ? '—'
                    : (memberNames.get(row.user_id) ?? '—')
                  : undefined
              "
              @select="(on) => tick(row, on)"
              @edit="row.id !== null && openForm({ transactionId: row.id })"
              @split="row.id !== null && openForm({ transactionId: row.id, split: true })"
              @planned="openPlanned(row)"
            />
          </template>
          <tr v-if="rows.length === 0">
            <td :colspan="columns" class="k-muted text-center ledger-empty">
              {{ t('transactions.no_results') }}
            </td>
          </tr>
        </tbody>
      </q-markup-table>
      <div v-if="page.search_truncated" class="k-muted spa-text-small ledger-truncated">
        {{ t('transactions.search_truncated') }}
      </div>
      <ledger-foot
        :total="page.total"
        :recorded="recorded.length"
        :upcoming="page.upcoming_count"
        :page="page.page"
        :pages="page.pages"
        :page-size="query.page_size"
        :grouping="query.grouping"
        @page="(to) => change({ page: to })"
        @page-size="(size) => change({ page_size: size })"
        @grouping="(value) => change({ grouping: value })"
      />
    </div>
  </div>

  <transaction-form
    v-if="form !== null"
    :key="formKey"
    v-bind="form"
    @saved="saved"
    @closed="form = null"
  />
  <planned-dialog
    v-model="plannedOpen"
    :row="plannedRow"
    @record="(key) => openForm({ plannedKey: key })"
    @changed="reloadInPlace"
  />
  <bulk-category-dialog
    v-if="categoryType !== null"
    v-model="categoriseOpen"
    :ids="selected"
    :type="categoryType"
    :options="categories.value.value ?? []"
    @changed="reloadInPlace"
  />
  <confirm-dialog
    v-model="deleteOpen"
    wide
    :question="t('transactions.delete_confirm_multi', { count: selected.length })"
    @confirm="remove"
  />
</template>

<style scoped>
.ledger-screen {
  display: flex;
  flex-direction: column;
  gap: 20px;
}
.ledger-head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
}
.ledger-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}
.ledger-new {
  display: flex;
  align-items: center;
  gap: 7px;
}
/* The card's paper, not Quasar's white: `.k-table` clears the fill of what is inside it,
   and here it sits on the table's own card. The pinned last cell paints that paper. */
.ledger-table {
  background: transparent;
}
.ledger-table :deep(table) {
  /* Below this the description is too narrow to read; the table scrolls sideways and
     the row actions stay pinned to the card's right edge. */
  min-width: 960px;
  table-layout: fixed;
  width: 100%;
}
/* The tracks of `2a` (38 84 150 1fr 168 84 118 130 76). A cell pads its text 9px in, so
   the first column takes the card's 18px gutter less those 9px, and the last one its
   18px gutter and the 9px the actions start in from. */
.ledger-check {
  width: 47px;
}
.col-date {
  width: 84px;
}
.col-account {
  width: 150px;
}
/* `2a` gives the account name its whole 150px track; the description's own 9px
   inset keeps them apart, so the name does not lose 9px on its right as well. */
.ledger-table :deep(td.ledger-account) {
  padding-right: 0;
}
.col-category {
  width: 168px;
}
.col-type {
  width: 84px;
}
/* Amount is the one right-aligned column and ends its figures where the Tags track
   starts, as `2a` draws it. The owner asked for a gap there (2026-12-22): the
   artboard's figures and tag pills touch, and so did "AMOUNTTAGS" in the header, so the
   tags track starts 16px after the figures end. */
.col-amount {
  width: 127px;
}
.col-tags {
  width: 137px;
}
.ledger-table :deep(th.col-amount) {
  padding-right: 0;
}
.ledger-table :deep(th.col-tags) {
  padding-left: 16px;
}
.col-added {
  width: 120px;
}
.col-actions {
  width: 103px;
}
/* The row actions never scroll out of sight: on a phone, or with the household's extra
   column, the last cell sticks to the right edge, as DataTable's does on a phone. */
.ledger-table :deep(tr > :last-child:not([colspan])) {
  position: sticky;
  right: 0;
  background: var(--k-surface);
}
.ledger-table :deep(tr.selected > :last-child),
.ledger-table :deep(tbody tr:hover > :last-child:not([colspan])) {
  background: var(--k-row-hover);
}
.ledger-band-line {
  display: flex;
  align-items: center;
  gap: 8px;
  /* Only the type: the cell draws the band's fill and rule. The 11px line is 16.5px
     here and about 13px in `2a`, whose band is 29px high. */
  margin: -1.5px 0;
  background: none;
  border-bottom: 0;
}
.ledger-empty {
  padding: 24px 18px;
}
.ledger-truncated {
  padding: 8px 18px;
}
</style>

<style>
/* The ledger takes the wide page of the old one (`page_layout(wide=True)`). */
.spa-page:has(.ledger-screen) {
  max-width: 96rem;
}
</style>
