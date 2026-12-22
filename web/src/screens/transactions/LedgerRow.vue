<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * One row of the ledger (artboard `2a`). A planned row is a promise, not a record: it
 * has no checkbox, and a click opens its plan instead of the form.
 */
import { computed } from 'vue';
import IconButton from '../../components/IconButton.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { signedFiguresText } from '../../money';
import { amountTone, shortDate, splitSummary, upcomingText } from './ledgerText';

const props = defineProps<{
  row: components['schemas']['LedgerRow'];
  selected: boolean;
  /** The "Added by" cell: the member's name, or `undefined` when the column is not shown. */
  addedBy?: string | undefined;
}>();
const emit = defineEmits<{ select: [on: boolean]; edit: []; split: []; planned: [] }>();

const isSplit = computed(() => props.row.splits.length > 0);
const amount = computed(() => signedFiguresText(props.row.amount));
const tone = computed(() => amountTone(props.row));

/** A click on the row, but not on one of its own controls. */
function open(event: MouseEvent): void {
  const target = event.target as HTMLElement | null;
  if (target?.closest('button, a, .q-checkbox, .q-chip')) return;
  if (props.row.planned) emit('planned');
  else emit('edit');
}
</script>

<template>
  <q-tr
    class="ledger-row"
    :class="{ 'k-planned-row': row.planned, selected }"
    :data-row-id="row.id ?? undefined"
    :data-planned-key="row.planned?.key"
    @click="open"
  >
    <q-td class="ledger-check">
      <q-checkbox
        v-if="!row.planned"
        dense
        color="info"
        :model-value="selected"
        :aria-label="t('common.select_row', { name: row.description || shortDate(row.date) })"
        @update:model-value="(on: boolean) => emit('select', on)"
      />
    </q-td>
    <q-td class="k-mono k-muted spa-text-small">
      {{ shortDate(row.date) }}
      <div v-if="row.planned" class="k-upcoming-when">
        {{ upcomingText(row.planned.days_ahead) }}
      </div>
      <q-tooltip>{{ row.date }}</q-tooltip>
    </q-td>
    <q-td class="ledger-clip">
      {{ row.account_name }}
      <q-tooltip>{{ row.account_name }}</q-tooltip>
    </q-td>
    <q-td class="ledger-clip">
      <div class="ledger-line">
        <q-icon
          v-if="row.has_notes"
          name="sticky_note_2"
          size="xs"
          color="primary"
          class="notes-row-icon"
          :aria-label="t('transactions.has_notes_tooltip')"
        >
          <q-tooltip>{{ row.notes }}</q-tooltip>
        </q-icon>
        <span class="ledger-text">
          {{ row.description }}
          <q-tooltip v-if="row.description">{{ row.description }}</q-tooltip>
        </span>
      </div>
    </q-td>
    <q-td>
      <div class="ledger-line">
        <template v-if="isSplit">
          <q-icon name="call_split" size="xs" class="split-row-icon">
            <q-tooltip>{{ splitSummary(row) }}</q-tooltip>
          </q-icon>
          <span>{{ t('transactions.split_category', { count: row.splits.length }) }}</span>
        </template>
        <span v-else-if="row.category" class="k-cat-pill ledger-text">
          {{ row.category.label }}
          <q-tooltip>{{ row.category.label }}</q-tooltip>
        </span>
        <span v-else class="k-muted">—</span>
        <span
          v-if="row.investment_contribution"
          class="k-contribution-chip"
          data-testid="contribution-chip"
          >{{ t('transactions.investment_contribution') }}</span
        >
      </div>
    </q-td>
    <q-td class="k-muted spa-text-small">{{ t(`common.${row.type}`) }}</q-td>
    <q-td class="text-right k-mono ledger-amount">
      <span :class="tone">{{ amount }}</span>
    </q-td>
    <q-td class="k-tags-cell">
      <q-chip
        v-for="tag in row.tags"
        :key="tag.id"
        :icon="tag.icon"
        dense
        outline
        class="ledger-tag spa-text-small"
        :style="{ borderColor: tag.color, color: tag.color }"
        >{{ tag.name }}</q-chip
      >
    </q-td>
    <q-td v-if="addedBy !== undefined" class="k-muted spa-text-small ledger-clip">
      {{ addedBy }}
      <q-tooltip>{{ addedBy }}</q-tooltip>
    </q-td>
    <q-td class="text-right ledger-actions">
      <q-chip v-if="row.planned" dense outline class="k-planned-chip spa-text-small">
        <icon-button
          icon="open_in_new"
          size="sm"
          class="k-row-action"
          :name="t('transactions.open_planned')"
          :tooltip="false"
          @click.stop="emit('planned')"
        />
        <span>{{ t('transactions.planned_chip') }}</span>
        <q-tooltip>{{ t('transactions.planned_row_tooltip') }}</q-tooltip>
      </q-chip>
      <template v-else>
        <icon-button
          icon="edit"
          size="sm"
          class="k-row-action"
          :name="t('common.edit')"
          :tooltip="false"
          @click="emit('edit')"
        />
        <icon-button
          v-if="!isSplit && row.type !== 'transfer'"
          icon="call_split"
          size="sm"
          class="k-row-action"
          :name="t('transactions.split')"
          @click="emit('split')"
        />
      </template>
    </q-td>
  </q-tr>
</template>

<style scoped>
.ledger-row {
  cursor: pointer;
}
.ledger-check {
  width: 38px;
}
.ledger-clip {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ledger-line {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}
.ledger-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 100%;
}
.ledger-amount {
  font-variant-numeric: tabular-nums;
}
.ledger-tag {
  margin: 1px 4px 1px 0;
}
.ledger-actions {
  white-space: nowrap;
}
</style>
