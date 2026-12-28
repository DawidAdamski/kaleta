<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The fund's yearly costs, grouped by top-level category (KAL-IRR-007), with the
 * monthly figure of each and the totals, all from the plan. A folded group is the
 * page's to keep (`folded`).
 */
import IconButton from '../../../components/IconButton.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';
import AppLink from '../../../shell/AppLink.vue';
import { groupLabel, groupSummary, keyText, monthText } from './irregularText';

type Schemas = components['schemas'];
type Item = Schemas['IrregularItemResponse'];
type Plan = Schemas['IrregularFundPlan'];

const props = defineProps<{ plan: Plan; folded: ReadonlySet<string>; readOnly: boolean }>();
const emit = defineEmits<{
  add: [];
  edit: [item: Item];
  delete: [item: Item];
  fold: [key: string, folded: boolean];
}>();

function itemsOf(group: Schemas['IrregularFundGroup']): Item[] {
  return group.item_ids
    .map((id) => props.plan.items.find((item) => item.id === id))
    .filter((item): item is Item => item !== undefined);
}

function derivedOf(group: Schemas['IrregularFundGroup']): Schemas['DerivedFundItem'][] {
  return (props.plan.derived_items ?? []).filter((line) =>
    group.derived_sources.includes(line.source),
  );
}

function toggle(key: string, open: boolean): void {
  emit('fold', key, !open);
}
</script>

<template>
  <q-card class="k-surface fund-section" flat>
    <div class="section-head">
      <h3 class="k-heading spa-text-heading">{{ t('irregular_fund.items_title') }}</h3>
      <q-btn
        v-if="!readOnly"
        flat
        dense
        no-caps
        color="primary"
        icon="add"
        :label="t('irregular_fund.add_item')"
        @click="$emit('add')"
      />
    </div>
    <div v-if="!plan.items.length && !plan.derived_items?.length" class="spa-text-body k-muted">
      {{ t('irregular_fund.no_items') }}
    </div>
    <div v-else class="items-scroll">
      <div class="items-table">
        <div class="items-row items-header spa-text-small spa-strong k-muted">
          <span>{{ t('irregular_fund.item_name') }}</span>
          <span>{{ t('irregular_fund.due_month') }}</span>
          <span class="items-figure">{{ t('irregular_fund.yearly_amount') }}</span>
          <span class="items-figure">{{ t('irregular_fund.monthly') }}</span>
          <span />
        </div>
        <div
          v-for="group in plan.groups"
          :key="group.key"
          class="items-group"
          :data-testid="`irregular-group-${group.key.replace(':', '-')}`"
        >
          <button
            type="button"
            class="k-plain-button items-group-toggle"
            :aria-expanded="!folded.has(group.key)"
            @click="toggle(group.key, folded.has(group.key))"
          >
            <span class="items-group-text">
              <span class="spa-text-body">{{ groupLabel(group) }}</span>
              <span class="spa-text-small k-muted">{{ groupSummary(group) }}</span>
            </span>
            <q-icon
              name="keyboard_arrow_down"
              size="24px"
              :class="{ 'items-group-open': !folded.has(group.key) }"
            />
          </button>
          <q-slide-transition>
            <div v-show="!folded.has(group.key)">
              <div
                v-for="item in itemsOf(group)"
                :key="item.id"
                class="items-row spa-text-body"
                :data-testid="`irregular-item-${item.id}`"
              >
                <span class="items-name">{{ item.name }}</span>
                <span class="items-month">
                  {{ monthText(item.due_month) }}
                  <q-badge v-if="item.due_soon" color="warning" data-testid="irregular-due-soon">
                    {{ t('irregular_fund.due_soon') }}
                  </q-badge>
                </span>
                <span class="items-figure k-mono">{{ figuresText(item.yearly_amount) }}</span>
                <span class="items-figure k-mono spa-strong" data-testid="irregular-item-monthly">
                  {{ figuresText(item.monthly_contribution) }}
                </span>
                <span class="items-actions">
                  <template v-if="!readOnly">
                    <icon-button
                      icon="edit"
                      :name="t('common.edit')"
                      @click="$emit('edit', item)"
                    />
                    <icon-button
                      icon="delete"
                      color="negative"
                      :name="t('common.delete')"
                      @click="$emit('delete', item)"
                    />
                  </template>
                </span>
              </div>
              <div
                v-for="line in derivedOf(group)"
                :key="line.source"
                class="items-row spa-text-body"
                :data-testid="`irregular-derived-${line.source}`"
              >
                <span class="items-name">
                  <app-link v-if="line.href" :path="line.href">
                    {{ keyText(line.label_key, line.source) }}
                  </app-link>
                  <span v-else>{{ line.source }}</span>
                  <span v-if="line.hint_key" class="spa-text-small k-muted items-hint">
                    {{ keyText(line.hint_key, '') }}
                  </span>
                </span>
                <span>—</span>
                <span class="items-figure k-mono">{{ figuresText(line.yearly_amount) }}</span>
                <span
                  class="items-figure k-mono spa-strong"
                  data-testid="irregular-derived-monthly"
                >
                  {{ figuresText(line.monthly_contribution) }}
                </span>
                <span />
              </div>
            </div>
          </q-slide-transition>
        </div>
        <div class="items-row items-total spa-text-body spa-strong">
          <span>{{ t('common.total') }}</span>
          <span />
          <span class="items-figure k-mono">{{ figuresText(plan.yearly_total) }}</span>
          <span class="items-figure k-mono" data-testid="irregular-monthly-total">
            {{ figuresText(plan.monthly_total) }}
          </span>
          <span />
        </div>
      </div>
    </div>
  </q-card>
</template>

<style scoped>
.fund-section {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 20px;
  border-radius: 12px;
}
.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.items-scroll {
  overflow-x: auto;
}
.items-table {
  min-width: 600px;
}
.items-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 128px 128px 128px 80px;
  align-items: center;
  gap: 8px;
  padding: 4px 8px;
  border-bottom: 1px solid var(--k-border);
}
.items-name {
  display: flex;
  flex-direction: column;
  overflow-wrap: anywhere;
}
.items-hint {
  display: block;
}
.items-month {
  display: flex;
  align-items: center;
  gap: 4px;
}
.items-figure {
  text-align: right;
}
.items-actions {
  display: flex;
  justify-content: flex-end;
}
.items-group-toggle {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  min-height: 48px;
  margin-top: 8px;
  padding: 4px 16px;
}
.items-group-text {
  display: flex;
  flex-direction: column;
}
.items-group-toggle .q-icon {
  transition: transform 0.2s;
}
.items-group-open {
  transform: rotate(180deg);
}
.items-group .items-row {
  min-height: 49px;
  margin: 0 16px 0 8px;
}
.items-total {
  margin-top: 16px;
  padding-top: 8px;
  border-bottom: none;
}
</style>
