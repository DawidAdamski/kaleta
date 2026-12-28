<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * What moved on the fund's account, newest first (KAL-IRR-004, -005). A payment says
 * which item it paid, and that can be changed where it stands.
 */
import { computed } from 'vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';
import { ENTRY_KINDS, UNPLANNED, paidForOptions } from './irregularText';

type Schemas = components['schemas'];
type Entry = Schemas['IrregularFundEntry'];

const props = defineProps<{
  history: Schemas['IrregularFundHistory'];
  items: readonly Schemas['IrregularItemResponse'][];
  readOnly: boolean;
}>();
defineEmits<{ link: [entry: Entry, itemId: number | null] }>();

const options = computed(() => paidForOptions(props.items));

function paid(entry: Entry): boolean {
  return entry.kind === 'payment' || entry.kind === 'unplanned';
}
</script>

<template>
  <q-card class="k-surface fund-section" flat>
    <h3 class="k-heading spa-text-heading">{{ t('irregular_fund.history_title') }}</h3>
    <div v-if="!history.entries.length" class="spa-text-body k-muted">
      {{ t('irregular_fund.no_history') }}
    </div>
    <div
      v-for="entry in history.entries"
      :key="entry.transaction_id"
      class="history-row"
      :data-testid="`irregular-entry-${entry.transaction_id}`"
    >
      <span class="spa-text-body k-mono k-muted">{{ entry.date }}</span>
      <span class="spa-text-body history-description">{{ entry.description || '—' }}</span>
      <span class="history-kind">
        <template v-if="paid(entry)">
          <q-badge
            v-if="entry.kind === 'unplanned'"
            color="warning"
            data-testid="irregular-unplanned"
          >
            {{ t('irregular_fund.kind_unplanned') }}
          </q-badge>
          <span v-if="readOnly" class="spa-text-body">
            {{ entry.item_name ?? t('irregular_fund.unplanned_option') }}
          </span>
          <q-select
            v-else
            class="history-paid-for spa-text-body"
            :model-value="entry.item_id ?? UNPLANNED"
            :options="options"
            emit-value
            map-options
            dense
            borderless
            :aria-label="t('irregular_fund.paid_for')"
            data-testid="irregular-paid-for"
            @update:model-value="(id: number) => $emit('link', entry, id === UNPLANNED ? null : id)"
          />
        </template>
        <span v-else class="spa-text-body k-muted">{{ t(ENTRY_KINDS[entry.kind]) }}</span>
      </span>
      <span class="spa-text-body k-mono history-amount">{{ figuresText(entry.amount) }}</span>
    </div>
    <div v-if="history.has_more" class="spa-text-small k-muted">
      {{ t('irregular_fund.history_latest', { count: history.limit }) }}
    </div>
  </q-card>
</template>

<style scoped>
.fund-section {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 20px;
  border-radius: 12px;
}
.history-row {
  display: grid;
  grid-template-columns: 112px minmax(0, 1fr) 224px 128px;
  align-items: center;
  gap: 12px;
  min-height: 46px;
  padding: 4px 8px;
  border-bottom: 1px solid var(--k-border);
}
.history-description {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.history-kind {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.history-paid-for {
  flex: 1;
  min-width: 0;
}
.history-amount {
  text-align: right;
}
@media (max-width: 899px) {
  .history-row {
    grid-template-columns: auto minmax(0, 1fr) auto;
    grid-template-areas:
      'date description amount'
      'kind kind kind';
    gap: 4px 12px;
  }
  .history-row > :nth-child(1) {
    grid-area: date;
  }
  .history-description {
    grid-area: description;
  }
  .history-kind {
    grid-area: kind;
  }
  .history-amount {
    grid-area: amount;
  }
}
</style>
