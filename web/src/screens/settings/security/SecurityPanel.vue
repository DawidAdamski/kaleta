<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * Settings → Security: the data passphrase, two-factor authentication, signing out
 * everywhere and API tokens. Each section is a file of its own in this folder and
 * one line here; a section that needs a fresh code uses `../StepUpDialog.vue`.
 */
import TwoFactorSection from './TwoFactorSection.vue';
import ApiTokensSection from './ApiTokensSection.vue';
import PassphraseSection from './PassphraseSection.vue';
import SessionsSection from './SessionsSection.vue';
</script>

<template>
  <div class="security-panel" data-testid="security-panel">
    <two-factor-section />
    <passphrase-section />
    <sessions-section />
    <api-tokens-section />
  </div>
</template>

<style scoped>
.security-panel {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
</style>
