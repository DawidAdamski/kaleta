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
    <q-td>
      <span class="k-mono k-muted spa-text-small">{{ shortDate(row.date) }}</span>
      <div v-if="row.planned" class="k-upcoming-when">
        {{ upcomingText(row.planned.days_ahead) }}
      </div>
      <q-tooltip>{{ row.date }}</q-tooltip>
    </q-td>
    <q-td class="ledger-clip ledger-account">
      <span class="k-ink-2">{{ row.account_name }}</span>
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
          <q-icon name="call_split" size="15px" class="split-row-icon">
            <q-tooltip>{{ splitSummary(row) }}</q-tooltip>
          </q-icon>
          <!-- 12.5px ink-2, as `2a` writes "Split (3)": the theme's field label carries it. -->
          <span class="k-field-label ledger-split">{{
            t('transactions.split_category', { count: row.splits.length })
          }}</span>
        </template>
        <span
          v-else-if="row.category"
          class="k-cat-pill ledger-text ledger-pill"
          :class="{ 'ledger-pill--income': row.type === 'income' }"
        >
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
    <q-td>
      <span class="k-muted spa-text-small">{{ t(`common.${row.type}`) }}</span>
    </q-td>
    <q-td class="text-right k-mono spa-strong ledger-amount">
      <span :class="tone">{{ amount }}</span>
    </q-td>
    <q-td class="k-tags-cell">
      <!-- The outlined 11px pill of the contribution chip beside the category is the
           shape `2a` draws a tag in, with no icon; the tag's own colour replaces the
           accent. -->
      <div v-if="row.tags.length" class="ledger-tags">
        <span
          v-for="tag in row.tags"
          :key="tag.id"
          class="k-contribution-chip ledger-tag"
          :style="{ borderColor: tag.color, color: tag.color }"
        >
          {{ tag.name }}
        </span>
      </div>
    </q-td>
    <q-td v-if="addedBy !== undefined" class="ledger-clip">
      <span class="k-muted spa-text-small">{{ addedBy }}</span>
      <q-tooltip>{{ addedBy }}</q-tooltip>
    </q-td>
    <q-td class="text-right ledger-actions">
      <!-- One outlined button, the word its face: with an icon beside the word it did not
           fit the 76px actions track of `2a`. -->
      <q-btn
        v-if="row.planned"
        outline
        dense
        no-caps
        class="k-planned-chip spa-text-small ledger-planned"
        :label="t('transactions.planned_chip')"
        :aria-label="`${t('transactions.planned_chip')}: ${t('transactions.open_planned')}`"
        @click.stop="emit('planned')"
      >
        <q-tooltip>{{ t('transactions.planned_row_tooltip') }}</q-tooltip>
      </q-btn>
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
.split-row-icon {
  color: var(--k-accent-text);
}
.ledger-split {
  width: auto;
}
/* 11.5px, not the card's 12: the 13.5px line is 20px here and about 16px in `2a`, whose
   single-line rows are 44px high. */
.ledger-row > td {
  padding-top: 11.5px;
  padding-bottom: 11.5px;
}
/* See the Amount and Tags columns in TransactionsScreen.vue. */
.ledger-row td.ledger-amount {
  padding-right: 0;
}
.ledger-row td.k-tags-cell {
  padding-left: 16px;
}
.ledger-amount {
  font-variant-numeric: tabular-nums;
}
/* A ticked row is tinted as a row under the pointer is: `2a` draws both #FAF4E9. */
.ledger-row.selected {
  background: var(--k-row-hover);
}
/* Quasar shades a selected row's cells with a grey veil of its own; the fill above is
   the whole of it. */
.ledger-row.selected > td::after {
  background: none;
}
/* `2a` fills the pill with the hairline sand, a step darker than the sunken surface. Its
   pill is inline, so its padding does not raise the row: 1px here draws it as high
   (about 19px) in a row the 13.5px line holds at 44. */
.ledger-pill {
  padding-top: 1px;
  padding-bottom: 1px;
  background: var(--k-hairline);
}
/* An income category is tinted with the income colour (#E4EEE7, #2A5540 in `2a`). */
.ledger-pill--income {
  background: color-mix(in srgb, var(--k-income) 12%, var(--k-surface));
  color: color-mix(in srgb, var(--k-income) 80%, var(--k-ink));
}
/* The same for a tag: about 19px high, as `2a` draws its inline outline. */
/* A block, so that no baseline of the cell's line adds to the row; tags that wrap keep
   2px between their lines. */
.ledger-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 2px 4px;
}
.ledger-tag {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding-top: 0;
  padding-bottom: 0;
}
/* The buttons keep their 24px target, but take 20px of the row's height: `2a` draws the
   row 44px high around 17px icons. */
.ledger-planned {
  min-height: 0;
  padding: 0 8px;
  border-radius: 999px;
  vertical-align: top;
}
.ledger-planned::before {
  border-color: var(--k-chip-dash);
}
.ledger-actions .k-row-action {
  margin-top: -2px;
  margin-bottom: -2px;
  vertical-align: top;
}
.ledger-actions {
  white-space: nowrap;
}
</style>
