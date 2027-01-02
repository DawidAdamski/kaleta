<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * A new recovery code, shown once: copy it, download it, and say it was saved.
 * "Close" stays off until the box is ticked, because this is the only time the
 * code exists anywhere but on the member's own paper. Closing forgets it.
 */
import { Notify } from 'quasar';
import { ref, watch } from 'vue';
import { t } from '../../../i18n';
import { recoveryFile } from './passphraseForm';

const code = defineModel<string | null>({ required: true });
const saved = ref(false);
const open = ref(false);

watch(
  code,
  (now) => {
    saved.value = false;
    open.value = now !== null;
  },
  { immediate: true },
);

async function copy(): Promise<void> {
  if (code.value === null) return;
  await navigator.clipboard.writeText(code.value);
  Notify.create({ type: 'positive', message: t('bugreport.copied') });
}

function download(): void {
  if (code.value === null) return;
  const url = URL.createObjectURL(recoveryFile(t('unlock.recovery_file', { code: code.value })));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'kaleta-recovery-code.txt';
  link.click();
  URL.revokeObjectURL(url);
}

function close(): void {
  open.value = false;
  code.value = null;
}
</script>

<template>
  <q-dialog v-model="open" persistent :aria-label="t('unlock.recovery_title')">
    <q-card class="spa-form-card recovery-card">
      <h2 class="spa-text-heading">{{ t('unlock.recovery_title') }}</h2>
      <p class="spa-text-small k-muted">{{ t('unlock.recovery_hint') }}</p>
      <code class="spa-text-subheading recovery-code" data-testid="recovery-code">{{ code }}</code>
      <div class="spa-row">
        <q-btn
          outline
          color="primary"
          icon="content_copy"
          :label="t('unlock.recovery_copy')"
          @click="copy"
        />
        <q-btn
          outline
          color="primary"
          icon="download"
          :label="t('unlock.recovery_download')"
          @click="download"
        />
      </div>
      <q-checkbox v-model="saved" :label="t('unlock.recovery_saved')" />
      <div class="spa-dialog-actions">
        <q-btn color="primary" :label="t('common.close')" :disable="!saved" @click="close" />
      </div>
    </q-card>
  </q-dialog>
</template>

<style scoped>
.recovery-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  width: 440px;
  padding: 16px;
}
.recovery-card p {
  margin: 0;
}
.recovery-code {
  padding: 12px;
  border-radius: 8px;
  letter-spacing: 0.05em;
  text-align: center;
  user-select: all;
}
</style>
