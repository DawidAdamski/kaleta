<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** One card of the plan: its heading and action, what it pulls in, its lines and its total. */
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';
import PulledRows from './PulledRows.vue';

defineProps<{
  title: string;
  hint: string;
  /** Sections with lines of their own set them apart from the pulled rows. */
  ruled?: boolean;
  /** What to say instead of the lines, when there are none. */
  empty?: string | undefined;
  pulled: readonly components['schemas']['PulledLine'][];
  total: components['schemas']['SectionTotal'] | undefined;
}>();
</script>

<template>
  <q-card flat class="k-surface bbd-section">
    <div class="bbd-section-head">
      <slot name="title">
        <h3 class="spa-text-heading k-heading">{{ title }}</h3>
      </slot>
      <slot name="action" />
    </div>
    <div class="spa-text-body k-muted">{{ hint }}</div>
    <div class="bbd-section-body">
      <pulled-rows :rows="pulled" />
      <q-separator v-if="ruled && pulled.length" class="bbd-rule" />
      <div v-if="empty" class="spa-text-body k-muted bbd-empty">{{ empty }}</div>
      <slot />
      <div v-if="total" class="bbd-total">
        <div v-if="total.pulled !== null" class="spa-text-small k-muted">
          {{ t('budget_builder.pulled_subtotal', { amount: figuresText(total.pulled) }) }}
        </div>
        <div class="spa-text-body spa-strong k-muted">
          {{ t('budget_builder.section_total', { amount: figuresText(total.total) }) }}
        </div>
      </div>
    </div>
  </q-card>
</template>

<style scoped>
.bbd-section {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 20px;
  border-radius: 12px;
}
.bbd-section-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}
.bbd-section-body {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 8px;
}
.bbd-rule {
  margin: 4px 0;
}
.bbd-empty {
  padding: 8px 0;
}
.bbd-total {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
}
</style>
