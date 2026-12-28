<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Safety & Reserve Funds: every fund with its progress, as bars or reservoirs. `show`
 * and `layout` live in the address, as links and tests use them; `focus=<id>` (a
 * wizard action) scrolls to that fund and marks it.
 */
import { Notify } from 'quasar';
import { computed, nextTick, ref, shallowRef, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { api } from '../../../api/client';
import { useAnswer, useList } from '../../../api/list';
import ConfirmDialog from '../../../components/ConfirmDialog.vue';
import LoadFailed from '../../../components/LoadFailed.vue';
import PageTitle from '../../../components/PageTitle.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import ArchivedFundCard from './ArchivedFundCard.vue';
import CloseGoalDialog from './CloseGoalDialog.vue';
import ContributeDialog from './ContributeDialog.vue';
import FundCard from './FundCard.vue';
import FundForm from './FundForm.vue';
import { otherAccounts } from './fundText';

type Card = components['schemas']['ReserveFundCard'];
type Show = 'all' | 'goals';
type Layout = 'bars' | 'reservoirs';

const route = useRoute();
const router = useRouter();
const show = computed<Show>(() => (route.query.show === 'goals' ? 'goals' : 'all'));
const layout = computed<Layout>(() =>
  route.query.layout === 'reservoirs' ? 'reservoirs' : 'bars',
);
const focusId = computed(() => Number(route.query.focus) || null);

const board = useAnswer(() =>
  api.GET('/api/v1/reserve-funds/board', { params: { query: { show: show.value } } }),
);
const accounts = useList(() => api.GET('/api/v1/accounts/'));
const accountList = computed(() => accounts.items.value ?? []);
/** The cards' buttons need the accounts: neither is shown before both are known. */
const ready = computed(
  () => board.value.value !== null && (accounts.items.value !== null || accounts.failed.value),
);
watch(show, () => void board.reload());

/** The page's address for a filter and a layout, without the defaults. */
function go(next: { show?: Show; layout?: Layout }): void {
  const wanted = { show: next.show ?? show.value, layout: next.layout ?? layout.value };
  const query: Record<string, string> = {};
  if (wanted.show !== 'all') query.show = wanted.show;
  if (wanted.layout !== 'bars') query.layout = wanted.layout;
  void router.replace({ query });
}

const showOptions = computed(() => [
  { value: 'all', label: t('safety_funds.filter_all') },
  { value: 'goals', label: t('safety_funds.filter_goals') },
]);
const layoutOptions = computed(() => [
  { value: 'bars', label: t('safety_funds.layout_bars') },
  { value: 'reservoirs', label: t('safety_funds.layout_reservoirs') },
]);

const subject = shallowRef<Card | null>(null);
const formOpen = ref(false);
const deleteOpen = ref(false);
const contributeOpen = ref(false);
const closeOpen = ref(false);
const busy = ref(false);

function openForm(fund: Card | null): void {
  if (accountList.value.length === 0) {
    Notify.create({ type: 'warning', message: t('safety_funds.need_account') });
    return;
  }
  subject.value = fund;
  formOpen.value = true;
}

function openContribute(fund: Card): void {
  if (otherAccounts(accountList.value, fund).length === 0) {
    Notify.create({ type: 'warning', message: t('safety_funds.need_second_account') });
    return;
  }
  subject.value = fund;
  contributeOpen.value = true;
}

function openClose(fund: Card): void {
  subject.value = fund;
  closeOpen.value = true;
}

function askToDelete(fund: Card): void {
  subject.value = fund;
  deleteOpen.value = true;
}

async function reload(): Promise<void> {
  await board.reload();
}

/** One write at a time: a double click sends one request. */
async function once(act: () => Promise<void>): Promise<void> {
  if (busy.value) return;
  busy.value = true;
  try {
    await act();
  } finally {
    busy.value = false;
  }
}

function path(fund: Card) {
  return { params: { path: { fund_id: fund.id } } };
}

async function archive(fund: Card, back: boolean): Promise<void> {
  await once(async () => {
    const { response } = back
      ? await api.POST('/api/v1/reserve-funds/{fund_id}/unarchive', path(fund))
      : await api.POST('/api/v1/reserve-funds/{fund_id}/archive', path(fund));
    if (response.ok) {
      const message = back ? t('safety_funds.unarchived_msg') : t('safety_funds.archived_msg');
      Notify.create({ type: 'positive', message });
    }
    await reload();
  });
}

async function remove(): Promise<void> {
  const fund = subject.value;
  if (fund === null) return;
  await once(async () => {
    const { response } = await api.DELETE('/api/v1/reserve-funds/{fund_id}', path(fund));
    if (response.ok) Notify.create({ type: 'positive', message: t('safety_funds.deleted') });
    await reload();
  });
}

function openItems(fund: Card): void {
  void router.push(`/wizard/safety-funds/${fund.id}`);
}

/** A wizard action names one fund: bring it into view once the cards are drawn. */
const focusDone = ref<number | null>(null);
watch(
  () => [board.value.value, focusId.value] as const,
  async ([answer, id]) => {
    if (answer === null || id === null || focusDone.value === id) return;
    if (!answer.funds.some((fund) => fund.id === id)) return;
    focusDone.value = id;
    await nextTick();
    document
      .querySelector(`[data-fund-id="${id}"]`)
      ?.scrollIntoView({ block: 'center', behavior: 'instant' });
  },
);
</script>

<template>
  <page-title :title="t('safety_funds.title')" :subtitle="t('safety_funds.subtitle')">
    <div class="funds-controls">
      <q-btn-toggle
        :model-value="show"
        :options="showOptions"
        dense
        no-caps
        unelevated
        toggle-color="primary"
        role="group"
        :aria-label="t('safety_funds.filter_label')"
        @update:model-value="(value: Show) => go({ show: value })"
      />
      <q-btn-toggle
        :model-value="layout"
        :options="layoutOptions"
        dense
        no-caps
        unelevated
        toggle-color="primary"
        role="group"
        :aria-label="t('safety_funds.layout_label')"
        @update:model-value="(value: Layout) => go({ layout: value })"
      />
      <q-btn
        color="primary"
        icon="add"
        unelevated
        :label="show === 'goals' ? t('safety_funds.add_goal') : t('safety_funds.add')"
        :disable="!ready"
        @click="openForm(null)"
      />
    </div>
  </page-title>
  <load-failed v-if="board.value.value === null && board.failed.value" @retry="reload" />
  <div v-else-if="ready && board.value.value !== null" class="funds">
    <q-card v-if="board.value.value.funds.length === 0" class="k-surface funds-empty" flat>
      <q-icon name="savings" size="1.8rem" class="k-muted" />
      <div>
        <div class="spa-text-heading">{{ t('safety_funds.empty_heading') }}</div>
        <div class="spa-text-body k-muted">{{ t('safety_funds.empty_body') }}</div>
      </div>
    </q-card>
    <fund-card
      v-for="fund in board.value.value.funds"
      :key="fund.id"
      :fund="fund"
      :reservoirs="layout === 'reservoirs'"
      :focused="fund.id === focusId"
      @items="openItems(fund)"
      @contribute="openContribute(fund)"
      @edit="openForm(fund)"
      @close="openClose(fund)"
      @archive="archive(fund, false)"
      @delete="askToDelete(fund)"
    />
    <q-expansion-item
      v-if="board.value.value.archived.length"
      dense
      icon="archive"
      :label="t('safety_funds.archived_section_heading')"
      class="funds-archived"
    >
      <div class="funds-archived-body">
        <div class="spa-text-small k-muted">{{ t('safety_funds.archived_section_body') }}</div>
        <archived-fund-card
          v-for="fund in board.value.value.archived"
          :key="fund.id"
          :fund="fund"
          @unarchive="archive(fund, true)"
          @delete="askToDelete(fund)"
        />
      </div>
    </q-expansion-item>
  </div>
  <fund-form
    v-model="formOpen"
    :fund="subject"
    :goals-only="show === 'goals'"
    :accounts="accountList"
    :monthly-spending="board.value.value?.monthly_spending ?? '0.00'"
    :spending-targets="board.value.value?.spending_targets ?? []"
    @changed="reload"
  />
  <contribute-dialog
    v-model="contributeOpen"
    :fund="subject"
    :accounts="accountList"
    @changed="reload"
  />
  <close-goal-dialog
    v-model="closeOpen"
    :fund="subject"
    :accounts="accountList"
    @changed="reload"
  />
  <confirm-dialog
    v-model="deleteOpen"
    wide
    :title="t('safety_funds.confirm_delete_title')"
    :question="t('safety_funds.confirm_delete_body', { name: subject?.name ?? '' })"
    :action="{ label: t('safety_funds.confirm_delete_confirm'), icon: 'delete' }"
    @confirm="remove"
  />
</template>

<style scoped>
.funds-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.funds {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.funds-empty {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 20px;
  border-radius: 12px;
}
.funds-archived {
  margin-top: 16px;
}
.funds-archived-body {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 16px;
}
</style>
