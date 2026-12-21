<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import { computed } from 'vue';
import type { components } from '../../generated/api';
import { tagDefaults } from '../../generated/shared';
import IconButton from '../../components/IconButton.vue';
import { t } from '../../i18n';

const props = defineProps<{ tag: components['schemas']['TagResponse'] }>();
defineEmits<{ edit: []; delete: [] }>();
const color = computed(() => props.tag.color ?? tagDefaults.color);
</script>

<template>
  <q-card class="tag-card">
    <div class="tag-bar" :style="{ background: color }" />
    <div class="tag-body">
      <div class="tag-name-row">
        <q-icon :name="tag.icon ?? tagDefaults.icon" size="1.6rem" :style="{ color }" />
        <div class="tag-name">{{ tag.name }}</div>
      </div>
      <div v-if="tag.description" class="tag-description k-muted">{{ tag.description }}</div>
      <div class="tag-foot">
        <div class="tag-dot" :style="{ background: color }" />
        <div class="tag-color k-muted">{{ color }}</div>
        <icon-button
          icon="edit"
          :name="t('common.edit')"
          :tooltip="false"
          size="sm"
          color="primary"
          @click="$emit('edit')"
        />
        <icon-button
          icon="delete"
          :name="t('common.delete')"
          :tooltip="false"
          size="sm"
          color="negative"
          @click="$emit('delete')"
        />
      </div>
    </div>
  </q-card>
</template>

<style scoped>
.tag-card {
  display: flex;
  flex-direction: column;
  gap: 16px;
  overflow: hidden;
}
.tag-bar {
  height: 4px;
}
.tag-body {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 16px;
}
.tag-name-row {
  display: flex;
  align-items: center;
  gap: 12px;
}
.tag-name {
  font-size: 16px;
  font-weight: 700;
  line-height: 24px;
  overflow-wrap: anywhere;
}
.tag-description {
  font-size: 14px;
  line-height: 1.375;
  overflow-wrap: anywhere;
}
.tag-foot {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 4px;
}
.tag-dot {
  flex-shrink: 0;
  width: 12px;
  height: 12px;
  border-radius: 50%;
}
.tag-color {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 12px;
  line-height: 16px;
}
</style>
