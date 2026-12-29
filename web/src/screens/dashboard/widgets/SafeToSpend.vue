<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Safe to spend (artboard `1f`): what is left of this month once what is promised and
 * what is gone are set aside, what that is a day, and a bar of the three. The figures
 * and the bar's shares are `GET /reports/safe-to-spend`'s.
 *
 * On a phone it is the hero and stands on the ground; on the desktop grid it is one
 * card among the others.
 */
import { QCard } from 'quasar';
import { computed } from 'vue';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import { t, tPlural } from '../../../i18n';
import { figuresText, moneyText } from '../../../money';
import { useSessionStore } from '../../../stores/session';
import WidgetState from '../money/WidgetState.vue';
import { heroParts, widthStyle } from '../money/moneyText';
import { useNarrow } from '../narrow';

defineProps<{ cols: number; rows: number }>();

const session = useSessionStore();
const currency = computed(() => session.session?.currency ?? 'PLN');
const narrow = useNarrow();
const { value: stats, failed, reload } = useAnswer(() => api.GET('/api/v1/reports/safe-to-spend'));

const hero = computed(() => (stats.value === null ? null : heroParts(stats.value.free)));

/** The pace and the habit in one sentence; past the end, how far past it. */
const rateLine = computed(() => {
  const s = stats.value;
  if (s === null) return '';
  const avg = moneyText(s.trailing_avg_per_day, currency.value);
  return s.spendable
    ? t('dashboard.sts_rate_money', { amount: moneyText(s.per_day, currency.value), avg })
    : t('dashboard.sts_over_money', {
        amount: moneyText(s.free.replace(/^-/, ''), currency.value),
        avg,
      });
});

/** The three segments in the order they are drawn, with the amount each stands for. */
const segments = computed(() => {
  const s = stats.value;
  if (s === null || s.bar === null || s.bar === undefined) return [];
  return [
    {
      key: 'committed',
      label: t('dashboard.sts_committed'),
      pct: s.bar.committed_pct,
      amount: s.committed,
      tone: 'k-split--ink',
    },
    {
      key: 'spent',
      label: t('dashboard.sts_spent'),
      pct: s.bar.spent_pct,
      amount: s.spent,
      tone: 'k-split--spent',
    },
    {
      key: 'free',
      label: t('dashboard.sts_free'),
      pct: s.bar.free_pct,
      amount: s.bar.free_shown,
      tone: 'k-split--free',
    },
  ];
});
</script>

<template>
  <component
    :is="narrow ? 'div' : QCard"
    :class="narrow ? 'sts-ground' : 'k-surface k-dash-card dash-card dash-card--flush sts-card'"
  >
    <div v-if="stats === null || hero === null">
      <div class="k-eyebrow">{{ t('dashboard_widgets.safe_to_spend') }}</div>
      <div class="sts-wait"><widget-state :failed="failed" @retry="reload" /></div>
    </div>
    <template v-else>
      <div class="k-eyebrow">
        {{ tPlural('dashboard.sts_eyebrow', stats.days_left, { days: stats.days_left }) }}
      </div>
      <div class="k-dash-hero k-dash-hero--sts sts-hero">
        {{ hero.whole }}<span class="k-dash-hero__cents">{{ hero.cents }} {{ currency }}</span>
      </div>
      <div class="k-hero-rate sts-rate">{{ rateLine }}</div>
      <template v-if="segments.length > 0">
        <div class="k-split k-split--hero sts-bar">
          <template v-for="segment in segments" :key="segment.key">
            <div
              v-if="Number(segment.pct) > 0"
              class="k-split-seg"
              :class="segment.tone"
              :style="widthStyle(segment.pct)"
              role="img"
              :aria-label="`${segment.label}: ${figuresText(segment.amount)}`"
            />
          </template>
        </div>
        <div class="sts-legend">
          <div v-for="segment in segments" :key="segment.key" class="k-hero-legend sts-key">
            <!-- One face for word and figure, as `1f` sets the legend. -->
            <span>{{ segment.label }}</span>
            <span>{{ figuresText(segment.amount) }}</span>
          </div>
        </div>
      </template>
    </template>
  </component>
</template>

<style scoped src="../money/money.css"></style>
<style scoped>
.sts-ground {
  display: flex;
  flex-direction: column;
  width: 100%;
}
.sts-wait {
  margin-top: 10px;
}
.sts-hero {
  margin-top: 10px;
}
.sts-rate {
  margin-top: 10px;
}
.sts-bar {
  display: flex;
  width: 100%;
  margin-top: 18px;
  overflow: hidden;
}
.sts-legend {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  margin-top: 9px;
}
.sts-key {
  display: flex;
  align-items: baseline;
  gap: 4px;
  white-space: nowrap;
}
</style>
