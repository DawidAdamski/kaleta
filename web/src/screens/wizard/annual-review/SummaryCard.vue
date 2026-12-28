<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Step 1: the year's plan against its spending, per expense category. */
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';
import { figuresText } from '../../../money';

defineProps<{ summary: components['schemas']['AnnualSummaryResponse'] }>();
</script>

<template>
  <q-card flat class="k-surface anr-card">
    <h3 class="spa-text-heading k-heading">
      {{ t('annual_review.step_summary', { year: summary.year }) }}
    </h3>
    <div v-if="summary.rows.length === 0" class="spa-text-body k-muted">
      {{ t('annual_review.summary_empty') }}
    </div>
    <div v-else class="anr-table">
      <div class="anr-line anr-head spa-text-small spa-strong k-muted">
        <span class="anr-name">{{ t('common.category') }}</span>
        <span class="anr-figure">{{ t('annual_review.planned') }}</span>
        <span class="anr-figure">{{ t('annual_review.actual') }}</span>
        <span class="anr-figure">{{ t('annual_review.difference') }}</span>
      </div>
      <div
        v-for="row in summary.rows"
        :key="row.category_id"
        class="anr-line spa-text-body"
        :data-testid="`anr-summary-${row.category_id}`"
      >
        <span class="anr-name">{{ row.name }}</span>
        <span class="anr-figure k-mono">{{ figuresText(row.planned) }}</span>
        <span class="anr-figure k-mono">{{ figuresText(row.actual) }}</span>
        <span class="anr-figure k-mono" :class="{ 'text-negative': row.over_plan }">
          {{ figuresText(row.difference) }}
        </span>
      </div>
      <div class="anr-line anr-total spa-text-body spa-strong">
        <span class="anr-name">{{ t('common.total') }}</span>
        <span class="anr-figure k-mono" data-testid="anr-planned-total">
          {{ figuresText(summary.planned_total) }}
        </span>
        <span class="anr-figure k-mono" data-testid="anr-actual-total">
          {{ figuresText(summary.actual_total) }}
        </span>
        <span class="anr-figure k-mono">{{ figuresText(summary.difference_total) }}</span>
      </div>
    </div>
  </q-card>
</template>

<style scoped src="./review.css"></style>
