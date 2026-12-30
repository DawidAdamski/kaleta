<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * A list filter of the query as one pill: a dashed "+ Filter categories" while none
 * is chosen, "2 accounts ×" once some are. The pill says how many, not which, so
 * the line stays one line. Its menu is a list of checkboxes; the × clears it.
 */
import { ref } from 'vue';
import { t } from '../../../i18n';

export interface Choice {
  readonly value: number;
  readonly label: string;
}

const props = defineProps<{
  /** "Filter by Accounts", while nothing is chosen. */
  empty: string;
  /** "2 accounts", once something is. */
  chosen: string;
  choices: readonly Choice[];
  picked: readonly number[];
}>();
const emit = defineEmits<{ change: [picked: number[]] }>();
const open = ref(false);

function toggle(value: number): void {
  emit(
    'change',
    props.picked.includes(value)
      ? props.picked.filter((each) => each !== value)
      : [...props.picked, value],
  );
}
</script>

<template>
  <span class="k-filter-chip list-filter" :class="{ 'k-filter-chip--empty': picked.length === 0 }">
    <span
      class="list-filter-opener"
      role="button"
      tabindex="0"
      aria-haspopup="true"
      @click="open = true"
      @keydown.enter.prevent="open = true"
      @keydown.space.prevent="open = true"
    >
      <q-icon v-if="picked.length === 0" name="add" size="15px" />
      <span class="list-filter-text">{{ picked.length === 0 ? empty : chosen }}</span>
      <q-menu v-model="open" no-parent-event class="list-filter-menu">
        <div class="k-rail-eyebrow list-filter-hint">{{ t('reports.pick_hint') }}</div>
        <q-list dense>
          <q-item
            v-for="choice in choices"
            :key="choice.value"
            clickable
            @click="toggle(choice.value)"
          >
            <q-item-section side>
              <q-icon
                :name="picked.includes(choice.value) ? 'check_box' : 'check_box_outline_blank'"
                size="16px"
              />
            </q-item-section>
            <q-item-section>{{ choice.label }}</q-item-section>
          </q-item>
        </q-list>
      </q-menu>
    </span>
    <!-- The button is the span: a q-icon is always `aria-hidden`, which hid the control. -->
    <span
      v-if="picked.length > 0"
      class="k-muted list-filter-clear"
      role="button"
      tabindex="0"
      :aria-label="t('reports.clear_filter')"
      @click="$emit('change', [])"
      @keydown.enter.prevent="$emit('change', [])"
      @keydown.space.prevent="$emit('change', [])"
    >
      <q-icon name="close" size="15px" />
    </span>
  </span>
</template>

<style scoped>
.list-filter {
  gap: 7px;
}
.list-filter-opener {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}
.list-filter-text {
  white-space: nowrap;
}
.list-filter-clear {
  display: inline-flex;
  cursor: pointer;
}
.list-filter-hint {
  padding: 12px 16px 4px;
}
.list-filter-menu {
  max-height: 320px;
}
</style>
