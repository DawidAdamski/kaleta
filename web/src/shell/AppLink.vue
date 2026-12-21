<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** A link inside the app. To a screen that is not ported it is an ordinary one. */
import { computed } from 'vue';
import { RouterLink, useRouter } from 'vue-router';
import { isPorted } from '../router';

const props = defineProps<{ path: string }>();
const router = useRouter();
const ported = computed(() => isPorted(router, props.path));
</script>

<template>
  <router-link v-if="ported" :to="path"><slot /></router-link>
  <a v-else :href="path"><slot /></a>
</template>
