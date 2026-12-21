<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { reload } from './browser';
import LoadFailed from './components/LoadFailed.vue';
</script>

<template>
  <load-failed data-testid="boot-error" @retry="reload" />
</template>
