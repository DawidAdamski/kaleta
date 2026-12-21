<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** Asks before something is deleted. It closes whatever the answer was. */
import { t } from '../i18n';

defineProps<{ question: string }>();
defineEmits<{ confirm: [] }>();
const open = defineModel<boolean>({ required: true });
</script>

<template>
  <q-dialog v-model="open" :aria-label="question">
    <q-card class="spa-confirm-card">
      <div class="spa-confirm-question">{{ question }}</div>
      <div class="spa-dialog-actions">
        <q-btn v-close-popup flat color="primary" :label="t('common.cancel')" />
        <q-btn
          v-close-popup
          color="negative"
          icon="delete"
          :label="t('common.delete')"
          @click="$emit('confirm')"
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
.spa-confirm-question {
  font-size: 16px;
  line-height: 24px;
}
</style>
