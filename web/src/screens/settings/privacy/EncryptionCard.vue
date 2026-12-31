<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * What is encrypted and what the operator can still see, in ADR-35's words, for
 * this install's actual state: with encryption off nobody is told their data is.
 */
import { t } from '../../../i18n';

defineProps<{ enabled: boolean }>();

const DETAILS = [
  'settings.encryption_encrypted',
  'settings.encryption_visible',
  'settings.encryption_plain',
  'settings.encryption_limit',
] as const;
</script>

<template>
  <section class="k-surface encryption-card" data-testid="encryption-box">
    <div class="spa-row">
      <q-icon :name="enabled ? 'lock' : 'lock_open'" color="primary" size="sm" />
      <h3 class="spa-text-heading k-heading">{{ t('settings.encryption_title') }}</h3>
    </div>
    <p class="spa-text-body">
      {{ enabled ? t('settings.encryption_on') : t('settings.encryption_off') }}
    </p>
    <template v-if="enabled">
      <p v-for="key in DETAILS" :key="key" class="spa-text-body k-muted">{{ t(key) }}</p>
    </template>
  </section>
</template>

<style scoped>
.encryption-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 20px;
  border-radius: 12px;
}
.encryption-card p {
  margin: 0;
}
</style>
