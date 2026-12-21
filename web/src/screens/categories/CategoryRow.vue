<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
import IconButton from '../../components/IconButton.vue';
import { t } from '../../i18n';
import { holdsSubscriptions, type Category } from './tree';

defineProps<{ category: Category; nested: boolean }>();
defineEmits<{ add: []; edit: []; delete: [] }>();
</script>

<template>
  <div class="k-cat-row category-row" :class="{ 'category-row--nested': nested }">
    <template v-if="nested">
      <q-icon name="subdirectory_arrow_right" size="14px" class="k-muted" />
      <div class="k-subcat-label spa-text-body category-name">{{ category.name }}</div>
    </template>
    <template v-else>
      <q-icon name="folder_open" size="14px" />
      <div class="spa-text-body spa-strong category-name">{{ category.name }}</div>
      <icon-button
        icon="add_circle_outline"
        :name="t('categories.add_subcategory')"
        size="sm"
        color="grey-6"
        @click="$emit('add')"
      />
    </template>
    <icon-button
      icon="edit"
      :name="t('common.edit')"
      :tooltip="false"
      size="sm"
      color="primary"
      @click="$emit('edit')"
    />
    <icon-button
      v-if="!holdsSubscriptions(category)"
      icon="delete"
      :name="t('common.delete')"
      :tooltip="false"
      size="sm"
      color="negative"
      @click="$emit('delete')"
    />
  </div>
</template>

<style scoped>
.category-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 16px;
  /* Its colour is the theme's, from `k-cat-row`. */
  border-bottom-width: 1px;
  border-bottom-style: solid;
}
.category-row--nested {
  padding: 4px 16px 4px 40px;
}
.category-name {
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
}
</style>
