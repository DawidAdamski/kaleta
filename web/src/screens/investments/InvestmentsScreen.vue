<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Holdings, their purchases, prices and contributions (KAL-INV-001..009). Prices are
 * entered by hand (ADR-40). Figures and totals per currency are the API's; nothing
 * is added up here. After every change the list and the totals are read again.
 */
import { Notify } from 'quasar';
import { computed, ref, shallowRef } from 'vue';
import { api } from '../../api/client';
import { useAnswer, useList } from '../../api/list';
import ConfirmDialog from '../../components/ConfirmDialog.vue';
import LoadFailed from '../../components/LoadFailed.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import HoldingCard from './HoldingCard.vue';
import HoldingForm from './HoldingForm.vue';
import { gainTone, moneyText, signedMoneyText } from './investText';
import LinkDialog from './LinkDialog.vue';
import PriceForm from './PriceForm.vue';
import PurchaseForm from './PurchaseForm.vue';

type Holding = components['schemas']['HoldingSnapshotResponse'];
type Candidate = components['schemas']['ContributionCandidate'];

/** As many as the old picker offered. */
const CANDIDATES = 50;

const { items: holdings, failed, reload } = useList(() => api.GET('/api/v1/holdings/'));
const totals = useAnswer(() => api.GET('/api/v1/holdings/totals'));

/** The totals stand over the list, so neither is shown until both are known. */
const ready = computed(() => totals.value.value !== null || totals.failed.value);

async function reloadAll(): Promise<void> {
  await Promise.all([reload(), totals.reload()]);
}

const subject = shallowRef<Holding | null>(null);
const addOpen = ref(false);
const purchaseOpen = ref(false);
const priceOpen = ref(false);
const deleteOpen = ref(false);
const linkOpen = ref(false);
const linking = ref<number | null>(null);
const candidates = shallowRef<readonly Candidate[]>([]);

function openPurchase(holding: Holding): void {
  subject.value = holding;
  purchaseOpen.value = true;
}

function openPrice(holding: Holding): void {
  subject.value = holding;
  priceOpen.value = true;
}

function askToDelete(holding: Holding): void {
  subject.value = holding;
  deleteOpen.value = true;
}

/** The choices are read when they are asked for; with none, there is nothing to open. */
async function openLink(purchaseId: number): Promise<void> {
  const { data } = await api.GET('/api/v1/holdings/contribution-candidates', {
    params: { query: { limit: CANDIDATES } },
  });
  if (data === undefined) return;
  if (data.length === 0) {
    Notify.create({ type: 'warning', message: t('investments.link_no_tx') });
    return;
  }
  candidates.value = data;
  linking.value = purchaseId;
  linkOpen.value = true;
}

async function unlink(purchaseId: number): Promise<void> {
  await api.DELETE('/api/v1/holdings/purchases/{purchase_id}/contribution', {
    params: { path: { purchase_id: purchaseId } },
  });
  await reloadAll();
}

async function deletePurchase(purchaseId: number): Promise<void> {
  await api.DELETE('/api/v1/holdings/purchases/{purchase_id}', {
    params: { path: { purchase_id: purchaseId } },
  });
  await reloadAll();
}

async function toggleArchive(holding: Holding): Promise<void> {
  await api.PATCH('/api/v1/holdings/{holding_id}', {
    params: { path: { holding_id: holding.id } },
    body: { archived: !holding.archived },
  });
  await reloadAll();
}

async function remove(): Promise<void> {
  const holding = subject.value;
  if (holding === null) return;
  await api.DELETE('/api/v1/holdings/{holding_id}', {
    params: { path: { holding_id: holding.id } },
  });
  await reloadAll();
}
</script>

<template>
  <div class="invest-screen">
    <div class="invest-intro">
      <div class="spa-text-body k-muted">{{ t('investments.intro') }}</div>
      <q-btn
        color="primary"
        icon="add"
        no-caps
        :label="t('investments.add_holding')"
        data-testid="add-holding"
        @click="addOpen = true"
      />
    </div>

    <load-failed v-if="holdings === null && failed" @retry="reloadAll" />
    <template v-else-if="holdings !== null && ready">
      <div v-if="(totals.value.value ?? []).length > 0" class="invest-totals">
        <div v-for="total in totals.value.value ?? []" :key="total.currency">
          <div class="spa-text-small k-muted">
            {{ t('investments.total_value', { currency: total.currency }) }}
          </div>
          <div
            class="spa-text-heading k-mono k-ink"
            :data-testid="`investments-total-${total.currency}`"
          >
            {{ moneyText(total.value, total.currency) }}
          </div>
          <div class="spa-text-small k-mono" :class="gainTone(total.gain)">
            {{ t('investments.total_gain', { gain: signedMoneyText(total.gain, total.currency) }) }}
          </div>
        </div>
      </div>
      <div v-if="holdings.length === 0" class="spa-text-body k-muted invest-empty">
        {{ t('investments.empty') }}
      </div>
      <holding-card
        v-for="holding in holdings"
        :key="holding.id"
        :holding="holding"
        @price="openPrice(holding)"
        @purchase="openPurchase(holding)"
        @archive="toggleArchive(holding)"
        @delete="askToDelete(holding)"
        @link="openLink"
        @unlink="unlink"
        @delete-purchase="deletePurchase"
      />
    </template>

    <holding-form v-model="addOpen" @changed="reloadAll" />
    <purchase-form v-model="purchaseOpen" :holding="subject" @changed="reloadAll" />
    <price-form v-model="priceOpen" :holding="subject" @changed="reloadAll" />
    <link-dialog
      v-model="linkOpen"
      :purchase-id="linking"
      :candidates="candidates"
      @changed="reloadAll"
    />
    <confirm-dialog
      v-model="deleteOpen"
      :title="t('investments.delete_confirm', { name: subject?.name ?? '' })"
      :question="t('investments.delete_hint')"
      @confirm="remove"
    />
  </div>
</template>

<style scoped>
.invest-screen {
  display: flex;
  flex-direction: column;
  gap: 20px;
}
.invest-intro {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.invest-totals {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 32px;
  margin-top: 8px;
}
.invest-empty {
  padding: 24px 0;
}
</style>

<style>
/* The wide page of the old one (`page_layout(wide=True)`). */
.spa-page:has(.invest-screen) {
  max-width: 96rem;
}
</style>
