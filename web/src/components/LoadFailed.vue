<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** In place of what could not be loaded: says so, and offers to try again. */
import { t } from '../i18n';

defineEmits<{ retry: [] }>();
</script>

<template>
  <div class="spa-load-failed" role="alert">
    <p>{{ t('common.load_failed') }}</p>
    <q-btn unelevated color="primary" :label="t('common.try_again')" @click="$emit('retry')" />
  </div>
</template>

<style scoped>
.spa-load-failed {
  max-width: 26rem;
  margin: 20vh auto 0;
  padding: 0 24px;
  text-align: center;
}
</style>
