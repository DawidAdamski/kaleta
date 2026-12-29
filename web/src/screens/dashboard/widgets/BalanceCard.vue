<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The total balance (artboard `1c`): one hero figure with muted cents, its change over
 * 30 days, and the largest accounts as quiet tiles under it, the rest in one more tile.
 * `GET /dashboard/balance` ranks and adds them up.
 */
import { computed } from 'vue';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';
import { useSessionStore } from '../../../stores/session';
import WidgetState from '../money/WidgetState.vue';
import { deltaParts, heroParts, TREND_CLASS } from '../money/moneyText';

defineProps<{ cols: number; rows: number }>();

const session = useSessionStore();
const currency = computed(() => session.session?.currency ?? 'PLN');
const { value: card, failed, reload } = useAnswer(() => api.GET('/api/v1/dashboard/balance'));
const hero = computed(() => (card.value === null ? null : heroParts(card.value.total)));
const delta = computed(() =>
  card.value === null ? null : deltaParts(card.value.delta, currency.value),
);
</script>

<template>
  <q-card class="k-surface k-dash-card dash-card dash-card--tight">
    <div class="k-eyebrow">{{ t('dashboard_widgets.balance_card') }}</div>
    <div v-if="card === null || hero === null" class="balance-wait">
      <widget-state :failed="failed" @retry="reload" />
    </div>
    <template v-else>
      <div class="k-dash-hero balance-hero">
        {{ hero.whole }}<span class="k-dash-hero__cents">{{ hero.cents }}</span>
      </div>
      <div class="k-dash-trend balance-trend">
        <span v-if="delta === null" class="k-trend--neutral">—</span>
        <template v-else>
          <span class="spa-strong balance-change" :class="TREND_CLASS[delta.trend]">
            {{ delta.change }}
          </span>
          <span class="k-muted">{{ delta.reference }}</span>
        </template>
      </div>
      <div class="balance-tiles">
        <div v-for="account in card.accounts" :key="account.id" class="k-account-chip balance-tile">
          <div class="k-card-caption balance-name">
            {{ account.name }}
            <q-tooltip>{{ account.name }}</q-tooltip>
          </div>
          <div class="k-dash-chip-figure">{{ figuresText(account.balance) }}</div>
        </div>
        <div v-if="card.other_count > 0" class="k-account-chip balance-tile">
          <div class="k-card-caption balance-name">
            {{ t('dashboard.other_accounts', { count: card.other_count }) }}
            <q-tooltip>{{ t('dashboard.other_accounts', { count: card.other_count }) }}</q-tooltip>
          </div>
          <div class="k-dash-chip-figure">{{ figuresText(card.other_total) }}</div>
        </div>
      </div>
    </template>
  </q-card>
</template>

<style scoped src="../money/money.css"></style>
<style scoped>
.balance-wait {
  margin-top: 12px;
}
.balance-hero {
  margin-top: 12px;
}
.balance-trend {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0 10px;
  margin-top: 8px;
}
.balance-tiles {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 22px;
}
.balance-tile {
  display: flex;
  flex-direction: column;
  gap: 2px;
  flex: 1;
  min-width: 128px;
  padding: 12px 14px;
  border-radius: 10px;
}
/* A long name is cut at its tile with an ellipsis; the tooltip keeps it whole. */
.balance-name {
  width: 100%;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}
</style>
