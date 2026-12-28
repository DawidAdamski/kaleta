<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/** The income or the expense tree: each root with its subcategories below it. */
import { computed } from 'vue';
import IconButton from '../../components/IconButton.vue';
import { t } from '../../i18n';
import CategoryRow from './CategoryRow.vue';
import { places, type Category, type CategoryType, type Place } from './tree';

const props = defineProps<{ type: CategoryType; roots: readonly Category[] }>();
defineEmits<{
  add: [parent: Category | null];
  edit: [place: Place];
  delete: [category: Category];
}>();

// The count badge takes the darker shade of its colour: white on Quasar's own red
// (3.7:1) or green (2.8:1) is below the 4.5:1 a number of two digits needs.
const look = computed(() =>
  props.type === 'income'
    ? { name: t('categories.income_type'), icon: 'trending_up', color: 'green', badge: 'green-9' }
    : { name: t('categories.expense'), icon: 'trending_down', color: 'red', badge: 'red-9' },
);
const rows = computed(() => props.roots.flatMap((root) => places(root)));
</script>

<template>
  <q-card class="k-surface category-group">
    <div class="category-group-head">
      <q-icon :name="look.icon" :color="look.color" size="20px" />
      <h3 class="k-heading spa-text-heading">{{ look.name }}</h3>
      <q-badge :color="look.badge" :label="rows.length" />
      <icon-button
        icon="add"
        :name="t('categories.add_type_category', { type: look.name })"
        size="sm"
        color="primary"
        @click="$emit('add', null)"
      />
    </div>
    <div v-if="rows.length === 0" class="category-group-empty spa-text-body k-muted">
      {{ t('categories.no_categories') }}
    </div>
    <div v-else>
      <category-row
        v-for="place in rows"
        :key="place.category.id"
        :category="place.category"
        :nested="place.parent !== null"
        @add="$emit('add', place.category)"
        @edit="$emit('edit', place)"
        @delete="$emit('delete', place.category)"
      />
    </div>
  </q-card>
</template>

<style scoped>
.category-group {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 20px;
  overflow: hidden;
  border-radius: 12px;
}
.category-group-head {
  display: flex;
  align-items: center;
  align-self: flex-start;
  gap: 8px;
  padding: 12px 16px;
  border-bottom: 1px solid;
}
.category-group-empty {
  padding: 12px 16px;
}
</style>
