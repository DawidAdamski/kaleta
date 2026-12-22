<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * What can be done with the ticked rows (artboard `2a`): pair two as a transfer, give
 * them one category, delete them. The total is the server's, one net per currency.
 */
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { signedFiguresText } from '../../money';
import { netsText, netTone } from './ledgerText';

defineProps<{
  count: number;
  /** `null` while the server is asked. */
  nets: readonly components['schemas']['CurrencyNet'][] | null;
  /** Whether the rows can take one category: all income or all expense, none split. */
  categorisable: boolean;
}>();
defineEmits<{ pair: []; categorise: []; delete: []; clear: [] }>();
</script>

<template>
  <div class="k-selection-bar selection-bar" data-selection-bar>
    <span class="spa-text-small spa-strong">{{ t('transactions.selected_count', { count }) }}</span>
    <span class="k-selection-divider" />
    <q-btn
      flat
      dense
      no-caps
      icon="compare_arrows"
      class="k-selection-action"
      data-mark-transfer
      :disable="count !== 2"
      :label="t('transactions.mark_as_transfer')"
      @click="$emit('pair')"
    >
      <q-tooltip>{{ t('transactions.mark_as_transfer_hint') }}</q-tooltip>
    </q-btn>
    <q-btn
      flat
      dense
      no-caps
      icon="sell"
      class="k-selection-action"
      data-change-category
      :disable="!categorisable"
      :label="t('transactions.change_category')"
      @click="$emit('categorise')"
    >
      <q-tooltip>{{
        categorisable
          ? t('transactions.change_category_hint', { count })
          : t('transactions.change_category_mixed')
      }}</q-tooltip>
    </q-btn>
    <q-btn
      flat
      dense
      no-caps
      icon="delete"
      class="k-selection-action k-selection-action--danger"
      :label="t('common.delete')"
      @click="$emit('delete')"
    >
      <q-tooltip>{{ t('transactions.delete_selected', { count }) }}</q-tooltip>
    </q-btn>
    <q-btn
      flat
      round
      dense
      size="sm"
      icon="close"
      class="k-selection-action"
      :aria-label="t('transactions.clear_selection')"
      @click="$emit('clear')"
    >
      <q-tooltip>{{ t('transactions.clear_selection') }}</q-tooltip>
    </q-btn>
    <div class="spa-grow" />
    <span class="k-muted spa-text-small">
      {{ t('transactions.selected_total') }}
      <q-tooltip>{{ t('transactions.selected_net') }}</q-tooltip>
    </span>
    <span class="k-mono spa-text-small spa-strong selection-total" data-selected-total>
      <span v-if="nets === null" class="k-muted">…</span>
      <span v-else-if="nets.length === 0" class="k-amount--neutral">{{
        signedFiguresText('0.00')
      }}</span>
      <span v-for="entry in nets ?? []" :key="entry.currency" :class="netTone(entry.net)">{{
        netsText([entry])
      }}</span>
    </span>
  </div>
</template>

<style scoped>
.selection-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 14px;
  padding: 11px 18px;
  border-radius: 10px;
}
.selection-total {
  display: flex;
  gap: 12px;
}
</style>
