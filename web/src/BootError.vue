<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { reload } from './browser';
import { t } from './i18n';
</script>

<template>
  <div class="spa-boot-error" role="alert" data-testid="boot-error">
    <p>{{ t('common.load_failed') }}</p>
    <q-btn unelevated color="primary" :label="t('common.try_again')" @click="reload" />
  </div>
</template>
