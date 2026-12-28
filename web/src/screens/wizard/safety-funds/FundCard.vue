<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** One live fund: its figures, its bar or reservoir, and what can be done with it. */
import { computed } from 'vue';
import IconButton from '../../../components/IconButton.vue';
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';
import FundReservoir from './FundReservoir.vue';
import { KIND_ICONS, STATUS_COLORS, STATUS_TEXT, goalPaceText } from './fundText';

type Card = components['schemas']['ReserveFundCard'];

const props = defineProps<{ fund: Card; reservoirs: boolean; focused: boolean }>();
defineEmits<{
  items: [];
  contribute: [];
  edit: [];
  close: [];
  archive: [];
  delete: [];
}>();

const goal = computed(() => props.fund.kind === 'vacation');
const color = computed(() => STATUS_COLORS[props.fund.status]);
/** The bar is drawn full at 100%; the figure above it says how far over. */
const bar = computed(() => Math.min(props.fund.percent, 100) / 100);
const pace = computed(() => goalPaceText(props.fund));
const coverage = computed(() => {
  const fund = props.fund;
  if (fund.survival_months !== null && fund.survival_months !== undefined) {
    return t('safety_funds.survival_months', {
      months: fund.survival_months,
      goal: fund.emergency_multiplier ?? 0,
    });
  }
  if (fund.kind !== 'emergency' || fund.months_of_coverage == null) return null;
  const months = fund.months_of_coverage;
  return fund.emergency_multiplier == null
    ? t('safety_funds.months_of_coverage', { months })
    : t('safety_funds.months_of_coverage_goal', { months, goal: fund.emergency_multiplier });
});
</script>

<template>
  <q-card
    class="k-surface fund-card"
    :class="{ 'fund-card--focused': focused }"
    :data-fund-id="fund.id"
    flat
  >
    <div class="fund-head">
      <div class="fund-name">
        <q-icon :name="KIND_ICONS[fund.kind]" size="1.6rem" color="primary" />
        <div>
          <div class="spa-text-heading">{{ fund.name }}</div>
          <div class="spa-text-body k-muted">{{ t(`safety_funds.kind_${fund.kind}`) }}</div>
        </div>
      </div>
      <div class="fund-actions">
        <div class="fund-figures">
          <div class="spa-text-subheading">
            {{ figuresText(fund.current_balance) }} / {{ figuresText(fund.target_amount) }}
          </div>
          <div class="spa-text-body" :class="STATUS_TEXT[fund.status]">{{ fund.percent }}%</div>
          <div v-if="fund.target_from_spending" class="spa-text-small k-muted">
            {{ t('safety_funds.target_derived_badge') }}
          </div>
        </div>
        <q-btn
          v-if="fund.kind === 'irregular'"
          flat
          dense
          no-caps
          color="primary"
          icon="list_alt"
          :label="t('safety_funds.items')"
          @click="$emit('items')"
        />
        <q-btn
          v-if="goal"
          flat
          dense
          no-caps
          color="primary"
          icon="savings"
          :label="t('safety_funds.contribute')"
          @click="$emit('contribute')"
        />
        <icon-button icon="edit" :name="t('safety_funds.edit')" @click="$emit('edit')" />
        <icon-button
          v-if="goal"
          icon="check_circle"
          :name="t('safety_funds.close_goal')"
          @click="$emit('close')"
        />
        <icon-button
          v-else
          icon="archive"
          :name="t('safety_funds.archive')"
          @click="$emit('archive')"
        />
        <icon-button
          icon="delete"
          color="negative"
          :name="t('safety_funds.delete')"
          @click="$emit('delete')"
        />
      </div>
    </div>
    <fund-reservoir
      v-if="reservoirs"
      :name="fund.name"
      :current="fund.current_balance"
      :target="fund.target_amount"
      :currency="fund.currency ?? ''"
      :level="fund.reservoir"
    />
    <div v-else class="fund-bar">
      <q-linear-progress
        :value="bar"
        size="8px"
        :color="color"
        :aria-label="`${fund.name}: ${fund.percent}%`"
      />
      <div
        v-for="tick in fund.month_ticks"
        :key="tick"
        class="fund-tick"
        :style="{ left: `${tick}%` }"
      />
    </div>
    <div class="fund-foot spa-text-body k-muted">
      <span>{{ t('safety_funds.backed_by', { account: fund.backing_account_name ?? '—' }) }}</span>
      <span v-if="pace">{{ pace }}</span>
      <span v-if="coverage">{{ coverage }}</span>
    </div>
  </q-card>
</template>

<style scoped>
.fund-card {
  padding: 20px;
  border-radius: 12px;
  scroll-margin-top: 80px;
}
.fund-card--focused {
  outline: 2px solid var(--k-accent-text);
  outline-offset: 2px;
}
.fund-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.fund-name {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
  overflow-wrap: anywhere;
}
.fund-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
}
.fund-figures {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  margin-right: 8px;
}
.fund-bar {
  position: relative;
  display: flex;
  align-items: center;
  height: 16px;
  margin-top: 28px;
}
.fund-bar .q-linear-progress {
  width: 100%;
}
.fund-tick {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 2px;
  background: rgb(15 23 42 / 70%);
  box-shadow: 0 0 0 1px rgb(255 255 255 / 35%);
  transform: translateX(-50%);
}
.fund-foot {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 4px 12px;
  margin-top: 24px;
}
</style>
