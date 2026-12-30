<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Recent transactions: the ten latest. A wide window gets artboard `1c`'s five-column
 * table, dated month-day (KAL-DSH-009); a phone `1f`'s two-line rows on the ground,
 * dated day.month, with no title and no "View all" (the band's heading is its title).
 * A transfer leg is signed by its direction and painted neutral (KAL-DSH-011).
 */
import type { QTableColumn } from 'quasar';
import { computed } from 'vue';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { signedListText } from '../../../money';
import { useOpenPage } from '../../../shell/navigation';
import { useNarrow } from '../narrow';
import ActivityCard from './ActivityCard.vue';

type Row = components['schemas']['DashboardRecentRow'];
type Tone = Row['tone'];

defineProps<{ cols: number; rows: number }>();

const TONE: Readonly<Record<Tone, string>> = {
  in: 'k-amount--in',
  out: 'k-amount--out',
  flat: 'k-amount--neutral',
};
const ALL_ROWS = { rowsPerPage: 0 };

const answer = useAnswer(() => api.GET('/api/v1/dashboard/recent-transactions'));
const recent = answer.value;
const failed = computed(() => answer.failed.value && recent.value === null);
const narrow = useNarrow();
const openPage = useOpenPage();

const columns = computed<QTableColumn<Row>[]>(() => [
  {
    name: 'date',
    label: t('common.date'),
    field: 'date',
    align: 'left',
    headerStyle: 'width: 88px',
  },
  {
    name: 'description',
    label: t('common.description'),
    field: 'description',
    align: 'left',
  },
  {
    name: 'account',
    label: t('common.account'),
    field: 'account',
    align: 'left',
    headerStyle: `width: ${ACCOUNT_SHARE}`,
  },
  {
    name: 'category',
    label: t('common.category'),
    field: 'category',
    align: 'left',
    headerStyle: `width: ${ACCOUNT_SHARE}`,
  },
  {
    name: 'amount',
    label: t('common.amount'),
    field: 'signed_amount',
    align: 'right',
    headerStyle: 'width: 130px',
  },
]);

/**
 * `1c`'s columns: 88px, 1.6fr 1.1fr 1.1fr of the rest, 130px. Account and category take
 * their share (1.1 of 3.8 of what the fixed columns leave, at 1c's width); the
 * description is what is left.
 */
const ACCOUNT_SHARE = '22.6%';

function toneClass(row: Row): string {
  return TONE[row.tone];
}

/** `09-26`: ten rows of the same year say nothing; the ledger has the full date. */
function monthDay(iso: string): string {
  return iso.slice(5, 10);
}

/** `03.07 · Żywność`, or the date alone for a row without a category (`1f`). */
function phoneMeta(row: Row): string {
  const date = `${row.date.slice(8, 10)}.${row.date.slice(5, 7)}`;
  return row.category === null ? date : `${date} · ${row.category}`;
}
</script>

<template>
  <div v-if="narrow && recent !== null && !failed" class="recent-phone">
    <div v-if="!recent.rows.length" class="k-muted spa-text-body">
      {{ t('dashboard.no_transactions') }}
    </div>
    <div v-for="row in recent.rows" :key="row.id" class="k-tx-row">
      <div class="recent-phone-text">
        <div class="k-tx-payee recent-line">{{ row.description || '—' }}</div>
        <div class="k-tx-meta recent-line">{{ phoneMeta(row) }}</div>
      </div>
      <span class="k-mono k-tx-amount recent-phone-amount" :class="toneClass(row)">
        {{ signedListText(row.signed_amount) }}
      </span>
    </div>
  </div>

  <activity-card
    v-else
    :title="t('dashboard.recent_transactions')"
    :loading="recent === null"
    :failed="failed"
    @retry="answer.reload"
  >
    <!-- "View all" sits on the title's line, as `1c` sets it. -->
    <template #action>
      <q-btn
        flat
        dense
        no-caps
        class="k-accent-text spa-text-small spa-strong recent-view-all"
        :label="`${t('dashboard.view_all')} →`"
        @click="openPage('/transactions')"
      />
    </template>
    <template v-if="recent">
      <div v-if="!recent.rows.length" class="k-muted spa-text-body">
        {{ t('dashboard.no_transactions') }}
      </div>
      <!-- `k-table` on a wrapper, as the theme's rules expect: on the table itself the
           card under it stays white. -->
      <div v-else class="k-table k-dash-tight recent-table">
        <q-table
          flat
          row-key="id"
          hide-pagination
          :rows="recent.rows"
          :columns="columns"
          :pagination="ALL_ROWS"
        >
          <template #body-cell-date="props">
            <q-td :props="props">
              <span class="k-cell-date">{{ monthDay(props.row.date) }}</span>
            </q-td>
          </template>
          <template #body-cell-description="props">
            <q-td :props="props" class="recent-description" :title="props.row.description ?? ''">
              {{ props.row.description || '—' }}
            </q-td>
          </template>
          <template #body-cell-account="props">
            <q-td :props="props" class="recent-account" :title="props.row.account ?? ''">
              {{ props.row.account ?? '—' }}
            </q-td>
          </template>
          <template #body-cell-category="props">
            <q-td :props="props">
              <span v-if="props.row.category === null" class="k-muted">—</span>
              <span
                v-else
                class="k-cell-chip recent-chip"
                :class="{ 'recent-chip--in': props.row.tone === 'in' }"
                :title="props.row.category"
                >{{ props.row.category }}</span
              >
            </q-td>
          </template>
          <template #body-cell-amount="props">
            <q-td :props="props">
              <span class="k-amount spa-strong" :class="toneClass(props.row)">
                {{ signedListText(props.row.signed_amount) }}
              </span>
            </q-td>
          </template>
        </q-table>
      </div>
    </template>
  </activity-card>
</template>

<style scoped>
.recent-phone {
  width: 100%;
}
.recent-phone-text {
  flex: 1;
  min-width: 0;
}
.recent-line {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.recent-phone-amount {
  flex: none;
}
/* The columns take the widths given them, as `1c`'s grid does. */
.recent-table :deep(.q-table) {
  table-layout: fixed;
}
/* Text starts on its column's edge, as in `1c`'s grid; the room is on the right. */
.recent-table :deep(.q-table th),
.recent-table :deep(.q-table td) {
  padding-left: 0;
  padding-right: 16px;
}
/* `1c`'s rows: 12px above and below the text, the header tracked .16em. */
.recent-table :deep(.q-table tbody td) {
  height: auto;
  padding-top: 12px;
  padding-bottom: 12px;
}
.recent-table :deep(.q-table th) {
  height: auto;
  padding-top: 0;
  padding-bottom: 10px;
  letter-spacing: 0.16em;
}
.recent-table :deep(.q-table thead tr) {
  height: auto;
}
/* The columns start and end on the card's padding, in line with the title. */
.recent-table :deep(.q-table th:first-child),
.recent-table :deep(.q-table td:first-child) {
  padding-left: 0;
}
.recent-table :deep(.q-table th:last-child),
.recent-table :deep(.q-table td:last-child) {
  padding-right: 0;
}
/* The pill's padding overhangs the line, as an inline pill's does in `1c`, so the
   row stays about 43px. */
.recent-chip {
  display: inline-block;
  margin: -2px 0;
  max-width: 160px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  vertical-align: middle;
}
/* Money coming in has a green pill, as `1c` tints the salary's. */
.recent-chip--in {
  background: var(--k-income-soft);
  color: var(--k-income-ink);
}
/* The account in muted ink, as `1c` sets it, over the theme's ink for every cell. */
.recent-table :deep(td.recent-account) {
  color: var(--k-muted);
}
/* No taller than the title it sits beside (`1c`). */
.recent-view-all {
  min-height: 0;
  padding: 0;
}
.recent-account {
  max-width: 200px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.recent-description {
  max-width: 280px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
