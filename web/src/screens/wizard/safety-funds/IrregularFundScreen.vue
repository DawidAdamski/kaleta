<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * One irregular-expenses fund (KAL-IRR): what it holds, the yearly costs it saves for
 * at a tenth a month, what Kaleta suggests, the monthly transfer that feeds it and
 * what moved on its account. An archived fund is shown read only. An address that is
 * no irregular fund goes back to the funds.
 */
import { Notify } from 'quasar';
import { computed, ref, shallowRef, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { api } from '../../../api/client';
import { useList } from '../../../api/list';
import { onRefusal } from '../../../api/session';
import ConfirmDialog from '../../../components/ConfirmDialog.vue';
import LoadFailed from '../../../components/LoadFailed.vue';
import PageTitle from '../../../components/PageTitle.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';
import AppLink from '../../../shell/AppLink.vue';
import FundingCard from './FundingCard.vue';
import HistoryCard from './HistoryCard.vue';
import ItemForm from './ItemForm.vue';
import ItemsCard from './ItemsCard.vue';
import LinkSuggestionDialog from './LinkSuggestionDialog.vue';
import PaymentForm from './PaymentForm.vue';
import SuggestionsCard from './SuggestionsCard.vue';

type Schemas = components['schemas'];
type Item = Schemas['IrregularItemResponse'];
type Suggestion = Schemas['IrregularSuggestion'];

const FUNDS = '/wizard/safety-funds';
const route = useRoute();
const router = useRouter();
const fundId = computed(() => Number(route.params.fund_id));

const plan = shallowRef<Schemas['IrregularFundPlan'] | null>(null);
const suggestions = shallowRef<readonly Suggestion[]>([]);
const history = shallowRef<Schemas['IrregularFundHistory'] | null>(null);
const failed = ref(false);
const folded = ref<ReadonlySet<string>>(new Set());
const accounts = useList(() => api.GET('/api/v1/accounts/'));
const categories = useList(() => api.GET('/api/v1/categories/options'));
const readOnly = computed(() => plan.value?.is_archived ?? false);

function leave(): void {
  void router.replace(FUNDS);
}

let latest = 0;
/** The plan, its suggestions and its history, shown together so nothing jumps. */
async function reload(): Promise<void> {
  latest += 1;
  const mine = latest;
  const path = { params: { path: { fund_id: fundId.value } } };
  const gone = [onRefusal('not_found', leave), onRefusal('validation_error', leave)];
  const [planned, suggested] = await Promise.all([
    api.GET('/api/v1/reserve-funds/{fund_id}/plan', { ...path, middleware: gone }),
    api.GET('/api/v1/reserve-funds/{fund_id}/suggestions', { ...path, middleware: gone }),
  ]);
  const moved =
    planned.data?.backing_account_id != null
      ? await api.GET('/api/v1/reserve-funds/{fund_id}/history', path)
      : null;
  if (mine !== latest) return;
  failed.value = planned.data === undefined;
  if (planned.data === undefined) return;
  plan.value = planned.data;
  suggestions.value = suggested.data ?? [];
  history.value = moved?.data ?? null;
}

async function readFolds(): Promise<void> {
  const { data } = await api.GET('/api/v1/reserve-funds/{fund_id}/folded-groups', {
    params: { path: { fund_id: fundId.value } },
    middleware: [onRefusal('not_found', () => undefined)],
  });
  if (data) folded.value = new Set(data.groups);
}

watch(
  fundId,
  () => {
    plan.value = null;
    void Promise.all([reload(), readFolds()]);
  },
  { immediate: true },
);

function fold(key: string, shut: boolean): void {
  const next = new Set(folded.value);
  if (shut) next.add(key);
  else next.delete(key);
  folded.value = next;
  void api.PUT('/api/v1/reserve-funds/{fund_id}/folded-groups', {
    params: { path: { fund_id: fundId.value } },
    body: { groups: [...next] },
  });
}

const editing = shallowRef<Item | null>(null);
const accepting = shallowRef<Suggestion | null>(null);
const itemOpen = ref(false);
const paymentOpen = ref(false);
const linkOpen = ref(false);
const deleteOpen = ref(false);
const busy = ref(false);

function openItem(item: Item | null, suggestion: Suggestion | null = null): void {
  editing.value = item;
  accepting.value = suggestion;
  itemOpen.value = true;
}

function openLink(suggestion: Suggestion): void {
  accepting.value = suggestion;
  linkOpen.value = true;
}

function askToDelete(item: Item): void {
  editing.value = item;
  deleteOpen.value = true;
}

async function once(act: () => Promise<void>): Promise<void> {
  if (busy.value) return;
  busy.value = true;
  try {
    await act();
  } finally {
    busy.value = false;
  }
}

async function remove(): Promise<void> {
  const item = editing.value;
  if (item === null) return;
  await once(async () => {
    const { response } = await api.DELETE('/api/v1/reserve-funds/{fund_id}/items/{item_id}', {
      params: { path: { fund_id: fundId.value, item_id: item.id } },
    });
    if (response.ok) Notify.create({ type: 'positive', message: t('irregular_fund.item_deleted') });
    await reload();
  });
}

async function dismiss(suggestion: Suggestion): Promise<void> {
  await once(async () => {
    const { response } = await api.POST('/api/v1/reserve-funds/{fund_id}/suggestions/dismiss', {
      params: { path: { fund_id: fundId.value } },
      body: { source_kind: suggestion.source_kind, source_id: suggestion.source_id },
    });
    if (response.ok) {
      Notify.create({ type: 'positive', message: t('irregular_fund.suggestion_dismissed') });
    }
    await reload();
  });
}

/** Also after a refusal: the row's choice goes back to what is stored. */
async function linkPayment(entry: Schemas['IrregularFundEntry'], itemId: number | null) {
  await once(async () => {
    await api.PUT('/api/v1/reserve-funds/{fund_id}/payments/{transaction_id}', {
      params: { path: { fund_id: fundId.value, transaction_id: entry.transaction_id } },
      body: { item_id: itemId },
    });
    await reload();
  });
}
</script>

<template>
  <div class="fund-page">
    <div class="fund-title">
      <app-link :path="FUNDS" class="spa-text-body k-muted fund-back">
        {{ t('irregular_fund.back') }}
      </app-link>
      <page-title :title="plan?.fund_name ?? ''" :subtitle="t('irregular_fund.subtitle')" />
    </div>
    <load-failed v-if="plan === null && failed" @retry="reload" />
    <template v-else-if="plan !== null">
      <div v-if="readOnly" class="k-surface fund-archived spa-text-body" role="status">
        <q-icon name="archive" size="1.3rem" class="k-muted" />
        {{ t('irregular_fund.archived_notice') }}
      </div>
      <q-card class="k-surface fund-balance" flat>
        <div>
          <div class="spa-text-body k-muted">{{ t('irregular_fund.holds') }}</div>
          <div class="spa-text-title k-mono" data-testid="irregular-balance">
            {{ figuresText(plan.balance) }}
          </div>
        </div>
        <q-btn
          v-if="plan.backing_account_id != null && !readOnly"
          color="primary"
          no-caps
          icon="payments"
          :label="t('irregular_fund.record_payment')"
          @click="paymentOpen = true"
        />
      </q-card>
      <items-card
        :plan="plan"
        :folded="folded"
        :read-only="readOnly"
        @add="openItem(null)"
        @edit="openItem"
        @delete="askToDelete"
        @fold="fold"
      />
      <suggestions-card
        v-if="suggestions.length && !readOnly"
        :suggestions="suggestions"
        @accept="(suggestion) => openItem(null, suggestion)"
        @link="openLink"
        @dismiss="dismiss"
      />
      <funding-card :plan="plan" :accounts="accounts.items.value ?? []" :read-only="readOnly" />
      <history-card
        v-if="history !== null"
        :history="history"
        :items="plan.items"
        :read-only="readOnly"
        @link="linkPayment"
      />
    </template>
  </div>
  <item-form
    v-model="itemOpen"
    :fund-id="fundId"
    :item="editing"
    :suggestion="accepting"
    :categories="categories.items.value ?? []"
    @changed="reload"
  />
  <payment-form
    v-model="paymentOpen"
    :fund-id="fundId"
    :items="plan?.items ?? []"
    :categories="categories.items.value ?? []"
    @changed="reload"
  />
  <link-suggestion-dialog
    v-model="linkOpen"
    :fund-id="fundId"
    :suggestion="accepting"
    :items="plan?.items ?? []"
    @changed="reload"
  />
  <confirm-dialog
    v-model="deleteOpen"
    :question="t('irregular_fund.delete_item_confirm', { name: editing?.name ?? '' })"
    @confirm="remove"
  />
</template>

<style scoped>
.fund-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.fund-title {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.fund-back {
  text-decoration: none;
}
.fund-archived {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 20px;
  border-radius: 12px;
}
.fund-balance {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 20px;
  border-radius: 12px;
}
</style>
