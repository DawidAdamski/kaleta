<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** How many budget rows carrying adds or changes, and the question whether to apply. */
import type { components } from '../../../generated/api';
import { t } from '../../../i18n';

defineProps<{ diff: components['schemas']['BudgetDiffResponse'] | null; nextYear: number }>();
const emit = defineEmits<{ confirm: [] }>();
const open = defineModel<boolean>({ required: true });

/** Once: the button is still there for the second half of a double click. */
function confirm(): void {
  if (!open.value) return;
  open.value = false;
  emit('confirm');
}
</script>

<template>
  <q-dialog v-model="open" :aria-label="t('budget_builder.diff_title')">
    <q-card class="anr-dialog">
      <h2 class="spa-text-heading">{{ t('budget_builder.diff_title') }}</h2>
      <div v-if="diff" class="spa-text-body k-muted">
        {{
          t('budget_builder.diff_summary', {
            added: diff.added.length,
            updated: diff.updated.length,
            unchanged: diff.unchanged_count,
          })
        }}
      </div>
      <div class="spa-text-body k-muted">
        {{ t('annual_review.carry_untouched', { next: nextYear }) }}
      </div>
      <div class="spa-dialog-actions">
        <q-btn v-close-popup flat color="primary" :label="t('common.cancel')" />
        <q-btn
          unelevated
          color="primary"
          icon="check"
          :label="t('budget_builder.apply_confirm')"
          @click="confirm"
        />
      </div>
    </q-card>
  </q-dialog>
</template>

<style scoped>
.anr-dialog {
  display: flex;
  flex-direction: column;
  gap: 8px;
  width: 560px;
  max-width: 100%;
  padding: 16px;
}
h2 {
  margin: 0;
}
</style>
