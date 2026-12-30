<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * The demo instance's notice (KAL-PLT-001): its data resets daily. Closed, it stays
 * closed for the rest of the session, as on the NiceGUI pages (`views/layout.py`).
 */
import { computed } from 'vue';
import { t } from '../i18n';
import { useSessionStore } from '../stores/session';

const session = useSessionStore();
const shown = computed(() => session.session?.demo_banner === true);
</script>

<template>
  <div v-if="shown" class="k-info-banner demo-banner" role="status">
    <q-icon name="info" size="20px" />
    <span class="spa-text-body demo-banner__text">{{ t('common.demo_banner') }}</span>
    <q-btn
      flat
      dense
      round
      icon="close"
      :aria-label="t('common.demo_dismiss')"
      @click="session.closeDemoBanner()"
    />
  </div>
</template>

<style scoped>
.demo-banner {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  margin-bottom: 12px;
  border-radius: 4px;
}
.demo-banner__text {
  flex-grow: 1;
}
</style>
