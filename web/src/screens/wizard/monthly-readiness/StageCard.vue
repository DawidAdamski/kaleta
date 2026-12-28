<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** One stage: done or not, its number and title, what it found, and its buttons. */
import { t, type MessageKey } from '../../../i18n';

defineProps<{
  number: number;
  title: MessageKey;
  done: boolean;
  complete: MessageKey;
  busy: boolean;
  /** Stage 3 marks itself with its copy, so its own mark is the quiet kind. */
  quietMark?: boolean;
}>();
defineEmits<{ mark: [done: boolean] }>();
</script>

<template>
  <q-card flat class="k-surface stage">
    <div class="stage-head">
      <q-icon
        :name="done ? 'check_circle' : 'radio_button_unchecked'"
        size="1.4rem"
        :class="done ? 'k-trend--pos' : 'k-muted'"
      />
      <span class="k-eyebrow">{{ t('monthly_readiness.stage_num', { n: number }) }}</span>
      <h3 class="k-heading spa-text-heading">{{ t(title) }}</h3>
    </div>
    <slot />
    <div class="stage-actions">
      <slot name="actions" />
      <q-btn
        v-if="done"
        flat
        size="sm"
        icon="undo"
        class="k-muted"
        :label="t('monthly_readiness.stage_undo')"
        :disable="busy"
        @click="$emit('mark', false)"
      />
      <q-btn
        v-else
        :flat="quietMark"
        :unelevated="!quietMark"
        size="sm"
        color="primary"
        icon="check"
        :label="t(complete)"
        :disable="busy"
        @click="$emit('mark', true)"
      />
    </div>
  </q-card>
</template>

<style scoped>
.stage {
  padding: 20px;
  border-radius: 12px;
}
.stage-head {
  display: flex;
  align-items: center;
  gap: 12px;
}
.stage-head h3 {
  margin: 0;
}
.stage-head .k-eyebrow {
  flex: none;
  white-space: nowrap;
}
.stage-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-top: 12px;
}
</style>
