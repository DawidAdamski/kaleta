<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Asks before something is deleted, or, with an `action` of its own, before
 * anything else that cannot be undone. It closes whatever the answer was.
 * The default slot goes under the question.
 */
import { t } from '../i18n';

const { title = '', action = undefined } = defineProps<{
  question: string;
  title?: string;
  /** For a question of two or three lines. */
  wide?: boolean;
  action?: { readonly label: string; readonly icon: string };
}>();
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
  <q-dialog v-model="open" :aria-label="title || question">
    <q-card
      class="spa-confirm-card"
      :class="{ 'spa-confirm-card--titled': title, 'spa-confirm-card--wide': wide }"
    >
      <h2 v-if="title" class="spa-text-heading">{{ title }}</h2>
      <div :class="title ? 'spa-confirm-body spa-text-body k-muted' : 'spa-text-body'">
        {{ question }}
      </div>
      <!-- What else the member should know before answering, such as an amount. -->
      <slot />
      <div class="spa-dialog-actions">
        <q-btn v-close-popup flat color="primary" :label="t('common.cancel')" />
        <q-btn
          color="negative"
          :icon="action?.icon ?? 'delete'"
          :label="action?.label ?? t('common.delete')"
          @click="confirm"
        />
      </div>
    </q-card>
  </q-dialog>
</template>

<style scoped>
.spa-confirm-card {
  display: flex;
  flex-direction: column;
  gap: 20px;
  width: 360px;
  padding: 16px;
}
.spa-confirm-card--wide {
  gap: 28px;
  width: 400px;
}
.spa-confirm-card--titled {
  gap: 12px;
  width: 440px;
}
.spa-confirm-body {
  margin-bottom: 4px;
}
</style>
