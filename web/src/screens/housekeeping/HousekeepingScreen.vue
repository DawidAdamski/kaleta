<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { Notify } from 'quasar';
import { computed } from 'vue';
import { api } from '../../api/client';
import { useAnswer } from '../../api/list';
import LoadFailed from '../../components/LoadFailed.vue';
import PageTitle from '../../components/PageTitle.vue';
import PayeeMergeSuggestion from '../../components/PayeeMergeSuggestion.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { moneyText } from '../../money';
import { useSessionStore } from '../../stores/session';
import DuplicateRow from './DuplicateRow.vue';
import HousekeepingSection from './HousekeepingSection.vue';
import MergeGroup from './MergeGroup.vue';
import { percent } from './percent';
import RecentMerges from './RecentMerges.vue';

type Schemas = components['schemas'];
type Proposal = Schemas['PayeeMergeProposalResponse'];

const { housekeeping_duplicate_days: days, payee_dedupe_max_distance: max_distance } =
  useSessionStore().current();
const transactions = useAnswer(() =>
  api.GET('/api/v1/housekeeping/transactions', { params: { query: { days } } }),
);
const payees = useAnswer(() =>
  api.GET('/api/v1/housekeeping/payees', { params: { query: { max_distance } } }),
);
const merges = useAnswer(() => api.GET('/api/v1/payees/merges/recent'));
const categories = useAnswer(() => api.GET('/api/v1/housekeeping/categories'));
const answers = [transactions, payees, merges, categories];
// Refs of the script's top level are unwrapped in the template; those in an object are not.
const duplicates = transactions.value;
const suggestions = payees.value;
const recent = merges.value;
const redundant = categories.value;

const failed = computed(() => answers.some(({ value, failed }) => !value.value && failed.value));

async function reload(): Promise<void> {
  await Promise.all(answers.map((answer) => answer.reload()));
}

/** A group that lost or gained a member is another question. */
function keyOf(group: { readonly items: readonly { readonly id: number }[] }): string {
  return group.items.map(({ id }) => id).join('-');
}

// After a refusal the page is read again as well: a row may have changed or be gone.
async function mergeTransactions(body: Schemas['DuplicateMerge']): Promise<void> {
  const { data } = await api.POST('/api/v1/housekeeping/transactions/merge', { body });
  if (data) {
    Notify.create({
      type: 'positive',
      message: t('housekeeping.merged_tx', { count: data.deleted }),
    });
  }
  await reload();
}

async function mergeCategories(body: Schemas['DuplicateMerge']): Promise<void> {
  const { data } = await api.POST('/api/v1/housekeeping/categories/merge', { body });
  if (data) {
    const message = t('housekeeping.merged_categories', { count: data.deleted });
    Notify.create({ type: 'positive', message });
  }
  await reload();
}

function nameTransaction(entry: Schemas['DuplicateTransactionResponse']): string {
  return `#${entry.id} · ${entry.date} · ${entry.description || '—'}`;
}

/** What the question says when `count` rows go; the change comes from the API. */
function balanceNote(group: Schemas['DuplicateTransactionGroup'], count: number): string {
  const change = moneyText(group.balance_changes[count - 1] ?? '0', group.currency);
  const amount = change.startsWith('-') ? change : `+${change}`;
  return t('housekeeping.separate_payments', { account: group.account, amount });
}

function nameCategory(category: Schemas['RedundantCategoryResponse']): string {
  return `${category.label} (${category.transaction_count})`;
}

function budgetNote({ shared_budget_months: count }: Schemas['RedundantCategoryGroup']): string {
  return count > 0 ? t('housekeeping.shared_budgets', { count }) : '';
}

function pairOf(proposal: Proposal): Schemas['PayeeGroupResponse'] {
  const { left_id, left_name, left_tx_count, right_id, right_name, right_tx_count } = proposal;
  return {
    keeper_id: left_id,
    items: [
      { id: left_id, name: left_name, transaction_count: left_tx_count },
      { id: right_id, name: right_name, transaction_count: right_tx_count },
    ],
  };
}

function captionOf({ score, reason }: Proposal): string {
  return t('housekeeping.proposal_caption', {
    score: percent(score),
    reason: t(`housekeeping.proposal_reason_${reason}`),
  });
}

async function dismiss({ left_id, right_id }: Proposal): Promise<void> {
  const { response } = await api.POST('/api/v1/payees/merges/proposals/dismiss', {
    body: { left_id, right_id },
  });
  if (response.ok) {
    Notify.create({ type: 'positive', message: t('housekeeping.proposal_dismissed') });
  }
  await reload();
}
</script>

<template>
  <div class="housekeeping-title">
    <page-title :title="t('housekeeping.title')" />
    <div class="spa-text-body k-muted">{{ t('housekeeping.subtitle') }}</div>
  </div>
  <!-- The cards stand under each other, so none is shown until all are known. -->
  <template v-if="duplicates && suggestions && recent && redundant">
    <housekeeping-section
      :title="t('housekeeping.transactions_heading')"
      :hint="t('housekeeping.transactions_hint')"
      :empty="t('housekeeping.transactions_empty')"
      :total="duplicates.total"
      :shown="duplicates.groups.length"
    >
      <merge-group
        v-for="group in duplicates.groups"
        :key="keyOf(group)"
        :group="group"
        :name-of="nameTransaction"
        :note="(count: number) => balanceNote(group, count)"
        choosable
        :merge="mergeTransactions"
      >
        <template #row="{ item }"
          ><duplicate-row :entry="item" :account="group.account"
        /></template>
      </merge-group>
    </housekeeping-section>
    <housekeeping-section
      :title="t('housekeeping.payees_heading')"
      :hint="t('housekeeping.payees_hint')"
      :empty="t('housekeeping.payees_empty')"
      :total="suggestions.total"
      :shown="suggestions.groups.length + suggestions.proposals.length"
    >
      <payee-merge-suggestion
        v-for="group in suggestions.groups"
        :key="keyOf(group)"
        :group="group"
        @changed="reload"
      />
      <payee-merge-suggestion
        v-for="proposal in suggestions.proposals"
        :key="`${proposal.left_id}-${proposal.right_id}`"
        :group="pairOf(proposal)"
        :caption="captionOf(proposal)"
        dismissible
        @changed="reload"
        @dismiss="dismiss(proposal)"
      />
    </housekeeping-section>
    <recent-merges v-if="recent.length > 0" :merges="recent" :reload="reload" />
    <housekeeping-section
      :title="t('housekeeping.categories_heading')"
      :hint="t('housekeeping.categories_hint')"
      :empty="t('housekeeping.categories_empty')"
      :total="redundant.total"
      :shown="redundant.groups.length"
    >
      <merge-group
        v-for="group in redundant.groups"
        :key="keyOf(group)"
        :group="group"
        :name-of="nameCategory"
        :note="() => budgetNote(group)"
        :merge="mergeCategories"
      >
        <template #row="{ item }">
          <div class="category-name spa-text-body">{{ item.label }}</div>
          <div class="spa-text-small k-muted">
            {{ t('housekeeping.transaction_count', { count: item.transaction_count }) }}
          </div>
        </template>
      </merge-group>
    </housekeeping-section>
  </template>
  <load-failed v-else-if="failed" @retry="reload" />
</template>

<style scoped>
.housekeeping-title {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.category-name {
  flex: 1;
  overflow-wrap: anywhere;
}
</style>
