<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The balance sheet (artboard `3b`): the headline with its two deltas and the bar of
 * what is held, owned and owed, the physical assets beside it, the stacked chart,
 * the two sides account by account, and the investments under them (plan
 * `net-worth-investments-placement`: beside the hero they stretched its row). The
 * net-worth statement was merged in: its CSV is exported from here.
 *
 * Everything is `GET /net-worth/sheet`, in the member's currency; a write to a
 * physical asset reads it again, so that the totals follow.
 */
import { useQuasar } from 'quasar';
import { computed, ref, shallowRef } from 'vue';
import { api } from '../../api/client';
import { useAnswer } from '../../api/list';
import EChart from '../../components/EChart.vue';
import type { ChartColours } from '../../components/charts';
import LoadFailed from '../../components/LoadFailed.vue';
import IconButton from '../../components/IconButton.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import AppLink from '../../shell/AppLink.vue';
import { useSessionStore } from '../../stores/session';
import { netTone } from '../transactions/ledgerText';
import { csvHref } from '../reports/csv';
import AssetForm from './AssetForm.vue';
import { netWorthChartOption } from './netWorthChart';
import {
  assetTypeText,
  deltaText,
  headline,
  plainText,
  sheetCsv,
  sheetMoney,
  wholeText,
} from './netWorthText';
import SheetCard from './SheetCard.vue';

type Asset = components['schemas']['NetWorthPhysicalAsset'];

const $q = useQuasar();
const session = useSessionStore();
const currency = computed(() => session.session?.currency ?? 'PLN');
const sheet = useAnswer(() =>
  api.GET('/api/v1/net-worth/sheet', { params: { query: { default_currency: currency.value } } }),
);

const formOpen = ref(false);
const editing = shallowRef<Asset | null>(null);

function openForm(asset: Asset | null): void {
  editing.value = asset;
  formOpen.value = true;
}

const figure = computed(() =>
  sheet.value.value === null ? null : headline(sheet.value.value.net_worth, currency.value),
);

/** The bar's parts, in its order: held, owned, invested (only with holdings), owed. */
const segments = computed(() => {
  const answer = sheet.value.value;
  if (answer === null || answer.split === null) return [];
  const { split } = answer;
  const parts = [
    {
      key: 'accounts',
      tone: 'k-split--asset',
      share: split.accounts,
      amount: answer.account_assets,
    },
    {
      key: 'physical',
      tone: 'k-split--asset-soft',
      share: split.physical,
      amount: answer.total_physical_assets,
    },
    {
      key: 'investments',
      tone: 'k-split--invest',
      share: split.investments,
      amount: answer.total_investments,
    },
    {
      key: 'liabilities',
      tone: 'k-split--owed',
      share: split.liabilities,
      amount: answer.total_liabilities,
    },
  ] as const;
  return parts.filter((part) => part.key !== 'investments' || answer.investments.length > 0);
});

const SEGMENT_NAMES = {
  accounts: 'net_worth.split_accounts',
  physical: 'net_worth.split_physical',
  investments: 'net_worth.split_investments',
  liabilities: 'net_worth.split_liabilities',
} as const;

const build = computed(() => {
  const history = sheet.value.value?.history ?? [];
  const narrow = $q.screen.lt.sm;
  return (colours: ChartColours) => netWorthChartOption(history, colours, narrow);
});

const csv = computed(() => (sheet.value.value === null ? null : sheetCsv(sheet.value.value)));
</script>

<template>
  <load-failed v-if="sheet.value.value === null && sheet.failed.value" @retry="sheet.reload" />
  <div v-else-if="sheet.value.value !== null && figure !== null" class="nw-screen">
    <div class="nw-hero-row">
      <div class="nw-hero">
        <div class="k-eyebrow k-page-eyebrow nw-eyebrow" data-page-eyebrow>
          {{ t('net_worth.eyebrow', { months: sheet.value.value.history.length }) }}
        </div>
        <div class="nw-figure-row">
          <span
            class="k-nw-figure"
            :class="sheet.value.value.net_worth.startsWith('-') ? 'k-amount--out' : 'k-ink'"
            >{{ figure.whole }}</span><span class="k-nw-decimals">{{ figure.rest }}</span>
        </div>
        <div class="nw-deltas">
          <div class="nw-delta">
            <span class="k-delta-label">{{ t('net_worth.vs_30d_ago') }}</span>
            <span
              class="k-delta-figure"
              :class="
                sheet.value.value.delta_30d === null
                  ? 'k-muted'
                  : netTone(sheet.value.value.delta_30d)
              "
              >{{ deltaText(sheet.value.value.delta_30d) }}</span
            >
          </div>
          <div class="nw-delta">
            <span class="k-delta-label">{{ t('net_worth.vs_start_of_year') }}</span>
            <span
              class="k-delta-figure"
              :class="
                sheet.value.value.delta_ytd === null
                  ? 'k-muted'
                  : netTone(sheet.value.value.delta_ytd)
              "
              >{{ deltaText(sheet.value.value.delta_ytd) }}</span
            >
          </div>
        </div>
        <template v-if="segments.length > 0">
          <!-- The legend under it says the same in words, so the bar is a picture only. -->
          <div class="k-split nw-split" aria-hidden="true">
            <div
              v-for="part in segments"
              :key="part.key"
              class="k-split-seg"
              :class="part.tone"
              :style="{ width: `${part.share}%` }"
            />
          </div>
          <div class="nw-legend spa-text-small k-ink-2">
            <span v-for="part in segments" :key="part.key" class="nw-legend-item">
              <span class="k-split-dot" :class="part.tone" />
              {{ t(SEGMENT_NAMES[part.key]) }}
              <span class="k-mono k-ink">{{ wholeText(part.amount) }}</span>
            </span>
          </div>
        </template>
        <div v-if="sheet.value.value.unrated.length > 0" class="k-card-note nw-unrated" role="note">
          <q-icon name="currency_exchange" size="16px" class="k-muted" />
          <span>{{ t('net_worth.unrated', { names: sheet.value.value.unrated.join(', ') }) }}</span>
        </div>
      </div>

      <q-card class="k-surface k-card-wide nw-assets-card">
        <div class="nw-card-head nw-card-head--assets">
          <!-- 16px, not 3b's 15: the type scale has no 15px, and this is the size of
               every other card title on the page. -->
          <h3 class="k-card-title k-card-title--sm">{{ t('net_worth.physical_assets') }}</h3>
          <!-- 13.5px, the scale's size for a figure in a row; 3b's 13px is not on it. -->
          <span class="k-mono k-ink spa-text-cell spa-strong">{{
            sheetMoney(sheet.value.value.total_physical_assets, currency)
          }}</span>
        </div>
        <div
          v-if="sheet.value.value.physical_assets.length === 0"
          class="k-muted spa-text-body nw-none"
        >
          {{ t('net_worth.no_assets') }}
        </div>
        <div v-else class="nw-asset-rows">
          <div
            v-for="asset in sheet.value.value.physical_assets"
            :key="asset.id"
            class="k-asset-row nw-asset-row"
          >
            <span class="nw-clip" :title="asset.description || asset.name">{{ asset.name }}</span>
            <span class="k-muted k-chart-footnote">{{ assetTypeText(asset.type) }}</span>
            <span class="k-mono nw-right">{{ plainText(asset.value) }}</span>
            <span class="nw-right">
              <icon-button
                icon="edit"
                :name="t('common.edit')"
                :tooltip="false"
                size="9.33px"
                class="k-muted"
                @click="openForm(asset)"
              />
            </span>
          </div>
        </div>
        <div class="k-asset-add nw-add">
          <q-btn
            flat
            dense
            no-caps
            icon="add"
            class="k-asset-add-btn"
            :label="t('net_worth.add_asset')"
            @click="openForm(null)"
          />
        </div>
      </q-card>
    </div>

    <q-card class="k-surface k-card-feature nw-chart-card">
      <div class="nw-chart-head">
        <div>
          <h3 class="k-card-title">{{ t('net_worth.history') }}</h3>
          <div class="k-muted k-chart-footnote nw-chart-hint">
            {{ t('net_worth.history_hint') }}
          </div>
        </div>
        <div class="nw-chart-legend k-muted k-chart-footnote">
          <span class="nw-legend-item"
            ><span class="k-legend-dot k-split--asset" />{{ t('net_worth.assets') }}</span
          >
          <span class="nw-legend-item"
            ><span class="k-legend-dot k-split--owed" />{{ t('net_worth.liabilities') }}</span
          >
        </div>
      </div>
      <div class="nw-chart">
        <e-chart :build="build" :name="t('net_worth.chart_label')" />
      </div>
    </q-card>

    <div class="nw-sides">
      <sheet-card
        :title="t('net_worth.assets')"
        :total="sheet.value.value.total_assets"
        :currency="currency"
        :lines="sheet.value.value.assets"
      />
      <sheet-card
        :title="t('net_worth.liabilities')"
        :total="sheet.value.value.total_liabilities"
        :currency="currency"
        :lines="sheet.value.value.liabilities"
        owed
      >
        <!-- 3b counts the loans and their sum here. The sheet does not read personal
             loans (they are not on the balance sheet), so the note says where they are,
             as the old page did, and links there. -->
        <div class="k-card-note nw-loans">
          <q-icon name="handshake" size="17px" class="k-muted" />
          <span
            >{{ t('net_worth.loans_footnote') }}
            <app-link path="/wizard/personal-loans">{{
              t('net_worth.loans_footnote_link')
            }}</app-link></span
          >
        </div>
      </sheet-card>
    </div>

    <q-card
      v-if="sheet.value.value.investments.length > 0"
      class="k-surface k-card-wide nw-investments"
    >
      <div class="nw-card-head">
        <h3 class="k-card-title k-card-title--sm">
          <app-link path="/investments">{{ t('net_worth.investments') }}</app-link>
        </h3>
        <span class="k-delta-figure k-ink" data-testid="net-worth-investments-total">{{
          sheetMoney(sheet.value.value.total_investments, currency)
        }}</span>
      </div>
      <div role="table" :aria-label="t('net_worth.investments')">
        <div class="k-sheet-head nw-invest-cols" role="row">
          <span role="columnheader">{{ t('common.name') }}</span>
          <span role="columnheader">{{ t('investments.symbol') }}</span>
          <span role="columnheader" class="nw-right">{{ t('common.balance') }}</span>
        </div>
        <div
          v-for="holding in sheet.value.value.investments"
          :key="holding.id"
          class="k-sheet-row nw-invest-cols"
          role="row"
        >
          <span role="cell" class="nw-clip">{{ holding.name }}</span>
          <span role="cell" class="k-muted k-chart-footnote">{{ holding.symbol ?? '—' }}</span>
          <span role="cell" class="k-mono nw-right">{{ plainText(holding.value_in_default) }}</span>
        </div>
      </div>
    </q-card>

    <div v-if="csv !== null" class="nw-export">
      <q-btn
        outline
        no-caps
        class="k-accent-text"
        icon="download"
        :label="t('reports_lib.export_csv')"
        :href="csvHref(csv)"
        :download="csv.name"
      />
    </div>

    <asset-form v-model="formOpen" :asset="editing" :currency="currency" @changed="sheet.reload" />
  </div>
</template>

<style scoped>
.nw-screen {
  display: flex;
  flex-direction: column;
  gap: 28px;
}
.nw-hero-row {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  gap: 28px 48px;
}
.nw-hero {
  flex: 1 1 20rem;
  min-width: 0;
}
/* Artboard `3b` tracks this eyebrow at .22em, a little wider than the theme's .2em. */
.nw-eyebrow {
  margin-bottom: 0;
  letter-spacing: 0.22em;
}
.nw-figure-row {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 12px;
  margin: 12px 0 0;
}
.nw-deltas {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 28px;
  margin-top: 16px;
}
.nw-delta {
  display: flex;
  align-items: baseline;
  gap: 8px;
}
/* 3b's 26px, less the 3px the delta row's line box adds over 3b's. */
.nw-split {
  margin-top: 23px;
  max-width: 620px;
}
.nw-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 26px;
  margin-top: 11px;
  max-width: 620px;
}
.nw-legend-item {
  display: flex;
  align-items: center;
  gap: 7px;
}
.nw-unrated {
  margin-top: 16px;
  max-width: 620px;
}
/* Artboard `3b`: 420px of content inside 24px of padding. */
.nw-assets-card {
  flex: 0 0 468px;
  max-width: 100%;
  border-radius: 12px;
}
/* 3b's title line is 15px type with 14px under it; the page's taller line box is
   given back here, so the card keeps 3b's height. */
.nw-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 11px;
}
.nw-card-head h3 {
  margin: 0;
}
.nw-investments h3 :deep(a) {
  color: var(--k-ink);
  text-decoration: none;
}
/* One pencil, so the last column is the artboard's 30px. */
.nw-asset-row {
  grid-template-columns: minmax(0, 1fr) 96px 108px 30px;
}
.nw-asset-row:last-child {
  border-bottom: none;
}
.nw-asset-row :deep(.q-btn) {
  margin: -6px -6px -6px 0;
}
/* A flex row, so that no line box of the page's body text stands round the button,
   which is itself a little taller than 3b's line of 12.5px text. */
.nw-add {
  display: flex;
}
.nw-add :deep(.q-btn) {
  padding: 0;
  margin: -3px 0 -4px;
}
.nw-right {
  text-align: right;
}
.nw-clip {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.nw-none {
  padding: 8px 0 14px;
}
.nw-chart-card {
  border-radius: 12px;
}
.nw-chart-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px 24px;
  margin-bottom: 16px;
}
.nw-chart-head h3 {
  margin: 0;
}
/* 3b sets the hint 4px under a title of normal line height; the title's taller
   line box already holds that space. */
.nw-chart-hint {
  margin-top: 0;
}
.nw-chart-legend {
  display: flex;
  gap: 16px;
}
.nw-chart-legend .nw-legend-item {
  gap: 6px;
}
.nw-chart {
  height: 260px;
}
.nw-sides {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 20px;
}
/* 3b's note: 12px 14px of padding; its text stays at the scale's 12px, not 12.5. */
.nw-loans {
  margin-top: 16px;
  align-items: center;
  padding: 12px 14px;
}
.nw-investments {
  border-radius: 12px;
}
.nw-invest-cols {
  grid-template-columns: minmax(0, 1fr) 120px 160px;
  column-gap: 12px;
}
.nw-export {
  display: flex;
  justify-content: flex-end;
}
@media (max-width: 767.98px) {
  .nw-sides {
    grid-template-columns: minmax(0, 1fr);
  }
  .nw-assets-card {
    flex: 1 1 100%;
  }
  .nw-asset-row {
    grid-template-columns: minmax(0, 1fr) 84px 96px 30px;
  }
  .nw-invest-cols {
    grid-template-columns: minmax(0, 1fr) 64px 112px;
  }
}
</style>

<style>
/* As wide and as roomy as the old page (`page_layout(wide=True)`, `k-page--roomy`). */
.spa-page:has(.nw-screen) {
  max-width: 96rem;
}
@media (min-width: 768px) {
  .spa-page:has(.nw-screen) {
    padding: 36px 40px 44px;
  }
}
</style>
