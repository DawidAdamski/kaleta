<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * One headline figure of a report: an icon, what it is, and the amount, written by
 * the report (`moneyText`). `tone` colours the icon: money in, money out, or neither.
 */
import { computed } from 'vue';
import { toneClass as classOf, type FigureTone } from './parts';

const props = withDefaults(
  defineProps<{ label: string; value: string; icon: string; tone?: FigureTone }>(),
  { tone: 'neutral' },
);
const toneClass = computed(() => classOf(props.tone));
</script>

<template>
  <q-card flat class="k-surface report-figure">
    <q-icon :name="icon" size="2rem" :class="toneClass" />
    <div class="report-figure-text">
      <div class="k-muted spa-text-small report-figure-label">{{ label }}</div>
      <div class="k-ink k-mono spa-text-heading spa-strong" data-report-figure>{{ value }}</div>
    </div>
  </q-card>
</template>

<style scoped>
.report-figure {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 16px;
  border-radius: 12px;
}
.report-figure-text {
  min-width: 0;
}
.report-figure-label {
  text-transform: uppercase;
  letter-spacing: 0.05em;
}
</style>
