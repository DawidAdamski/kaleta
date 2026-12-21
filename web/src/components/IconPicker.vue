<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** All the icons one can choose, narrowed by a word of their name. */
import { computed, ref } from 'vue';
import { t } from '../i18n';
import IconButton from './IconButton.vue';
import { pickableIcons } from './pickableIcons';

const emit = defineEmits<{ pick: [icon: string] }>();
const open = defineModel<boolean>({ required: true });
const query = ref<string | null>('');
const shown = computed(() => {
  const needle = (query.value ?? '').trim().toLowerCase();
  return pickableIcons.filter((icon) => icon.includes(needle));
});

function pick(icon: string): void {
  emit('pick', icon);
  open.value = false;
}
</script>

<template>
  <q-dialog v-model="open" :aria-label="t('tags.pick_icon')" @before-show="query = ''">
    <q-card class="spa-picker">
      <h2 class="spa-picker-title">{{ t('tags.pick_icon') }}</h2>
      <q-input v-model="query" clearable dense :label="t('tags.search_icon')" />
      <div class="spa-picker-grid">
        <icon-button
          v-for="icon in shown"
          :key="icon"
          class="spa-picker-icon"
          color="primary"
          :icon="icon"
          :name="icon"
          @click="pick(icon)"
        />
      </div>
      <div class="spa-dialog-actions">
        <q-btn v-close-popup flat color="primary" :label="t('common.close')" />
      </div>
    </q-card>
  </q-dialog>
</template>

<style scoped>
.spa-picker {
  display: flex;
  flex-direction: column;
  gap: 12px;
  width: 600px;
  padding: 16px;
}
.spa-picker-title {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  line-height: 24px;
  letter-spacing: normal;
}
.spa-picker-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(52px, 1fr));
  gap: 4px;
  max-height: 340px;
  padding: 4px;
  overflow-y: auto;
}
.spa-picker-icon {
  width: 48px;
  height: 48px;
  font-size: 1.4rem;
}
</style>
