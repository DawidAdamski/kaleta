<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * An institution's logo, or the first letter of its name on its colour. The letter
 * is under the logo, so it is what one sees when the logo does not load. The name
 * always stands beside it, so a screen reader skips it.
 */
import { computed, ref } from 'vue';
import type { components } from '../generated/api';
import { institutionDefaults } from '../generated/shared';
import { logoUrl } from './institutionLogo';

const props = defineProps<{
  institution: components['schemas']['InstitutionResponse'];
  /** In a list row instead of on a card. */
  small?: boolean;
}>();
const letter = computed(() => ([...props.institution.name][0] ?? '?').toLocaleUpperCase());
const url = computed(() => (props.institution.has_logo ? logoUrl(props.institution) : null));
const brokenUrl = ref<string | null>(null);
</script>

<template>
  <div class="spa-avatar" :class="{ 'spa-avatar--small': small }" aria-hidden="true">
    <div
      class="spa-avatar-letter"
      :class="small ? 'spa-text-small' : 'spa-text-heading'"
      :style="{ background: institution.color ?? institutionDefaults.color }"
    >
      {{ letter }}
    </div>
    <img
      v-if="url !== null && url !== brokenUrl"
      class="spa-avatar-logo"
      alt=""
      :src="url"
      @error="brokenUrl = url"
    />
  </div>
</template>

<style scoped>
.spa-avatar {
  position: relative;
  flex: none;
  width: 40px;
  height: 40px;
}
.spa-avatar--small {
  width: 24px;
  height: 24px;
}
.spa-avatar-letter,
.spa-avatar-logo {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}
.spa-avatar-letter {
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  color: #fff;
}
.spa-avatar-logo {
  object-fit: contain;
  border-radius: 8px;
  background: #fff;
}
</style>
