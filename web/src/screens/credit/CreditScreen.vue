<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Credit: the cards and the loans, each on its tab with its own "New" button.
 * Every figure is the API's: what a card's account owes, its use of the limit and
 * its level, a loan's payment and what is left of it by schedule.
 */
import { computed, ref, shallowRef } from 'vue';
import { api } from '../../api/client';
import { useList } from '../../api/list';
import LoadFailed from '../../components/LoadFailed.vue';
import PageTitle from '../../components/PageTitle.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import CardForm from './CardForm.vue';
import CardItem from './CardItem.vue';
import LoanForm from './LoanForm.vue';
import LoanItem from './LoanItem.vue';

type Card = components['schemas']['CardView'];

const tab = ref<'cards' | 'loans'>('cards');
const cards = useList(() => api.GET('/api/v1/credit/cards'));
const loans = useList(() => api.GET('/api/v1/credit/loans'));
const free = useList(() => api.GET('/api/v1/credit/accounts'));
const freeAccounts = computed(() => free.items.value ?? []);

/** The card the form is about; `null` means a new one. */
const chosen = shallowRef<Card | null>(null);
const cardFormOpen = ref(false);
const loanFormOpen = ref(false);

function openCard(card: Card | null): void {
  chosen.value = card;
  cardFormOpen.value = true;
}

async function cardsChanged(): Promise<void> {
  await Promise.all([cards.reload(), free.reload()]);
}
</script>

<template>
  <page-title :title="t('credit.title')" :subtitle="t('credit.subtitle')" />
  <q-tabs v-model="tab" class="credit-tabs">
    <q-tab name="cards" icon="credit_card" :label="t('credit.tab_cards')" />
    <q-tab name="loans" icon="account_balance" :label="t('credit.tab_loans')" />
  </q-tabs>
  <q-tab-panels v-model="tab" class="credit-panels">
    <q-tab-panel name="cards" class="credit-panel">
      <div class="credit-actions">
        <q-btn
          unelevated
          size="sm"
          color="primary"
          icon="add"
          :label="t('credit.new_card')"
          @click="openCard(null)"
        />
      </div>
      <template v-if="cards.items.value !== null">
        <card-item
          v-for="card in cards.items.value"
          :key="card.id"
          :card="card"
          @edit="openCard(card)"
        />
        <q-card v-if="cards.items.value.length === 0" class="k-surface credit-empty">
          <div class="spa-text-body k-muted">{{ t('credit.cards_empty') }}</div>
        </q-card>
      </template>
      <load-failed v-else-if="cards.failed.value" @retry="cards.reload" />
    </q-tab-panel>
    <q-tab-panel name="loans" class="credit-panel">
      <div class="credit-actions">
        <q-btn
          unelevated
          size="sm"
          color="primary"
          icon="add"
          :label="t('credit.new_loan')"
          @click="loanFormOpen = true"
        />
      </div>
      <template v-if="loans.items.value !== null">
        <loan-item v-for="loan in loans.items.value" :key="loan.id" :loan="loan" />
        <q-card v-if="loans.items.value.length === 0" class="k-surface credit-empty">
          <div class="spa-text-body k-muted">{{ t('credit.loans_empty') }}</div>
        </q-card>
      </template>
      <load-failed v-else-if="loans.failed.value" @retry="loans.reload" />
    </q-tab-panel>
  </q-tab-panels>
  <card-form
    v-model="cardFormOpen"
    :card="chosen"
    :free-accounts="freeAccounts"
    @changed="cardsChanged"
  />
  <loan-form v-model="loanFormOpen" @changed="loans.reload" />
</template>

<style scoped>
.credit-tabs {
  margin-top: 16px;
}
.credit-panels {
  background: transparent;
}
.credit-panel {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 16px;
}
.credit-actions {
  display: flex;
  justify-content: flex-end;
}
.credit-empty {
  padding: 28px 20px;
  border-radius: 12px;
}
</style>
