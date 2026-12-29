<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** One credit card: what its account owes against the limit, and when to pay. */
import IconButton from '../../components/IconButton.vue';
import type { components } from '../../generated/api';
import { t } from '../../i18n';
import { figuresText } from '../../money';
import { barValue, dateText, LEVEL_COLOR, percentText, STATUS_COLOR } from './creditText';

type Card = components['schemas']['CardView'];

defineProps<{ card: Card }>();
defineEmits<{ edit: [] }>();
</script>

<template>
  <q-card class="k-surface credit-item" :data-card-id="card.id">
    <div class="credit-head">
      <div class="credit-who">
        <q-icon name="credit_card" size="1.6rem" class="text-primary" />
        <div class="credit-name">
          <div class="spa-text-heading k-ink credit-wrap">{{ card.account_name }}</div>
          <div class="spa-text-body k-muted">
            {{
              t('credit.card_subtitle', {
                balance: figuresText(card.current_balance),
                limit: figuresText(card.credit_limit),
                currency: card.currency,
              })
            }}
          </div>
        </div>
      </div>
      <div class="credit-figure">
        <div
          class="spa-text-heading spa-strong"
          :class="`text-${LEVEL_COLOR[card.utilization_level]}`"
        >
          {{ percentText(card.utilization_pct) }}
        </div>
        <div class="spa-text-small k-muted">{{ t('credit.card_utilization') }}</div>
      </div>
      <icon-button icon="edit" :name="t('credit.edit_card')" @click="$emit('edit')" />
    </div>
    <q-linear-progress
      class="credit-bar"
      size="8px"
      :value="barValue(card.utilization_pct)"
      :color="LEVEL_COLOR[card.utilization_level]"
    />
    <div class="credit-foot">
      <div>
        <div class="spa-text-small k-muted credit-label">{{ t('credit.next_due_label') }}</div>
        <div class="spa-text-body spa-strong">{{ dateText(card.next_due_at) }}</div>
      </div>
      <div class="credit-end">
        <div class="spa-text-small k-muted credit-label">{{ t('credit.min_payment_label') }}</div>
        <div class="spa-text-body spa-strong k-amount k-amount--out">
          {{ figuresText(card.min_payment) }} {{ card.currency }}
        </div>
      </div>
      <q-chip
        dense
        outline
        :color="STATUS_COLOR[card.status]"
        :label="t(`credit.status_${card.status}`)"
      />
    </div>
  </q-card>
</template>

<style scoped src="./credit.css"></style>
