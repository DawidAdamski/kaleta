<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** A colour as text, with a palette to pick it from. The API judges what was typed. */
import { ref } from 'vue';
import { t } from '../i18n';
import IconButton from './IconButton.vue';

defineProps<{ label: string }>();
const color = defineModel<string>({ required: true });
const picking = ref(false);
</script>

<template>
  <q-input v-model="color" :label="label">
    <template #append>
      <icon-button
        icon="colorize"
        :name="t('common.pick_color')"
        :dense="false"
        @click="picking = true"
      />
      <q-menu v-model="picking" no-parent-event>
        <q-color :model-value="color" @change="(picked) => (color = picked ?? '')" />
      </q-menu>
    </template>
  </q-input>
</template>
