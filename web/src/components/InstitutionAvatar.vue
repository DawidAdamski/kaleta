<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * An institution's logo, or its first letter on its colour. An account without one
 * keeps the space, so that names stay in line. It says nothing the name beside it
 * does not say.
 *
 * A logo may be an SVG from anywhere, so it is only ever an `<img>`.
 */
import { computed, ref, watch } from 'vue';
import type { components } from '../generated/api';

const { institution, size = 24 } = defineProps<{
  institution: components['schemas']['InstitutionResponse'] | undefined;
  size?: number;
}>();

const letter = computed(() => ([...(institution?.name ?? '')][0] ?? '?').toUpperCase());
/** With the time of the last change, because the browser keeps a logo for a while. */
const logo = computed(() =>
  institution?.has_logo
    ? `/api/v1/institutions/${institution.id}/logo?v=${encodeURIComponent(institution.updated_at)}`
    : undefined,
);
const broken = ref(false);
watch(logo, () => (broken.value = false));
</script>

<template>
  <div class="avatar" :style="{ width: `${size}px`, height: `${size}px` }" aria-hidden="true">
    <template v-if="institution">
      <div
        class="avatar-letter spa-text-small spa-strong"
        :style="{ background: institution.color ?? 'var(--k-muted)' }"
      >
        {{ letter }}
      </div>
      <img v-if="logo && !broken" class="avatar-logo" :src="logo" alt="" @error="broken = true" />
    </template>
  </div>
</template>

<style scoped>
.avatar {
  position: relative;
  flex: none;
}
.avatar-letter,
.avatar-logo {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}
.avatar-letter {
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  color: white;
  user-select: none;
}
.avatar-logo {
  border-radius: 8px;
  background: white;
  object-fit: contain;
}
</style>
