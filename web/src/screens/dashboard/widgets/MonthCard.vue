<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * This month (artboard `1c`): in, out and net, a bar filled to the share of income
 * kept with a tick at the target, and under a hairline the two slow figures, the
 * balance in 30 days and net worth. The prediction is a request of its own, so that
 * a slow forecast holds up only its own figure.
 *
 * On a phone (artboard `1f`) the card is the Month band's head: the three figures on
 * the ground, no bar and no footer, because the Watch band says those. They keep their
 * cents where `1f` sketches whole numbers: the API gives the figures to the cent, and
 * rounding money is the server's to do, not this page's.
 */
import { computed } from 'vue';
import { api } from '../../../api/client';
import { useAnswer } from '../../../api/list';
import { t } from '../../../i18n';
import { figuresText, signedListText } from '../../../money';
import { useSessionStore } from '../../../stores/session';
import PredictionFigure from '../money/PredictionFigure.vue';
import WidgetState from '../money/WidgetState.vue';
import { pctText, widthStyle } from '../money/moneyText';
import { useNarrow } from '../narrow';

defineProps<{ cols: number; rows: number }>();

const session = useSessionStore();
const currency = computed(() => session.session?.currency ?? 'PLN');
const narrow = useNarrow();
const {
  value: month,
  failed,
  reload,
} = useAnswer(() =>
  api.GET('/api/v1/dashboard/month', { params: { query: { currency: currency.value } } }),
);

const figures = computed(() =>
  month.value === null
    ? []
    : [
        {
          key: 'in',
          label: t('dashboard.month_in'),
          value: month.value.income,
          tone: 'k-amount k-amount--in',
          signed: false,
        },
        {
          key: 'out',
          label: t('dashboard.month_out'),
          value: month.value.expenses,
          tone: 'k-amount k-amount--out',
          signed: false,
        },
        // The net carries its sign either way (`+2 427,55`, `1c` and `1f`).
        {
          key: 'net',
          label: t('dashboard.net'),
          value: month.value.net,
          tone: 'k-ink',
          signed: true,
        },
      ],
);
</script>

<template>
  <div v-if="narrow" class="month-band">
    <widget-state v-if="month === null" :failed="failed" @retry="reload" />
    <div v-for="figure in figures" v-else :key="figure.key" class="month-band__figure">
      <div class="k-card-subtitle k-dash-label--band">{{ figure.label }}</div>
      <div class="k-dash-figure k-dash-figure--band month-band__value" :class="figure.tone">
        {{ (figure.signed ? signedListText : figuresText)(figure.value) }}
      </div>
    </div>
  </div>
  <q-card v-else class="k-surface k-dash-card dash-card dash-card--tight">
    <div class="k-eyebrow">{{ t('dashboard_widgets.month_card') }}</div>
    <div v-if="month === null" class="month-wait">
      <widget-state :failed="failed" @retry="reload" />
    </div>
    <template v-else>
      <div class="month-figures">
        <div v-for="figure in figures" :key="figure.key" class="month-figure">
          <div class="k-card-subtitle">{{ figure.label }}</div>
          <div class="k-dash-figure" :class="figure.tone">
            {{ (figure.signed ? signedListText : figuresText)(figure.value) }}
          </div>
        </div>
      </div>
      <div class="month-pace-head">
        <span class="k-dash-pace-label">
          {{
            month.rate_pct === null
              ? t('dashboard.savings_kept_none')
              : t('dashboard.savings_kept', { pct: month.rate_pct })
          }}
        </span>
        <span class="k-dash-pace-label">
          {{ t('dashboard.savings_target', { pct: month.target_pct }) }}
        </span>
      </div>
      <div
        class="k-pace k-pace--month month-pace"
        role="meter"
        aria-valuemin="0"
        aria-valuemax="100"
        :aria-valuenow="month.fill_pct"
        :aria-valuetext="pctText(month.rate_pct)"
        :aria-label="t('dashboard_widgets.savings_rate_kpi')"
      >
        <div
          class="k-pace__fill"
          :class="month.meets_target ? 'month-pace--met' : 'month-pace--short'"
          :style="widthStyle(month.fill_pct)"
        />
        <div class="k-pace__tick" :style="{ left: `${month.target_pct}%` }" />
      </div>
      <div class="month-spacer" />
      <div class="k-card-footer month-footer">
        <div class="month-stat">
          <div class="k-card-caption">{{ t('dashboard.balance_30') }}</div>
          <prediction-figure figure-class="k-dash-foot-figure" />
        </div>
        <div class="month-stat">
          <div class="k-card-caption">{{ t('dashboard.net_worth') }}</div>
          <div class="k-dash-foot-figure">{{ figuresText(month.net_worth) }}</div>
        </div>
      </div>
    </template>
  </q-card>
</template>

<style scoped src="../money/money.css"></style>
<style scoped>
.month-wait {
  margin-top: 14px;
}
/* As wide as their figures, 28px apart (`1c`); a narrow card wraps them. */
.month-figures {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 28px;
  margin-top: 14px;
}
.month-figure {
  display: flex;
  flex-direction: column;
  gap: 2px;
  flex: none;
  min-width: 0;
}
.month-pace-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-top: 20px;
}
.month-pace {
  width: 100%;
  margin-top: 6px;
}
.month-pace--met {
  background: var(--k-income);
}
.month-pace--short {
  background: var(--k-warning);
}
.month-spacer {
  flex: 1;
  min-height: 14px;
}
.month-footer {
  display: flex;
  flex-wrap: wrap;
  gap: 24px;
  padding-top: 18px;
}
.month-stat {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
/* Three equal columns with no gap between them (`1f`). */
.month-band {
  display: flex;
  gap: 0;
  width: 100%;
}
.month-band__figure {
  display: flex;
  flex-direction: column;
  gap: 2px;
  flex: 1;
  min-width: 0;
}
.month-band__value {
  margin-top: 2px;
}
</style>
