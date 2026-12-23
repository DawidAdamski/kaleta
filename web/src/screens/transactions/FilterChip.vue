<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * One filter of the ledger as a pill (artboard `2a`): its value when set (`PKO Konto
 * +2`), a dashed `+ Category` when not. The control behind it opens in a menu, by a
 * click, Enter or Space.
 */
import { ref } from 'vue';
import { t } from '../../i18n';

const props = defineProps<{ name: string; value: string; extra?: string }>();
defineEmits<{ clear: [] }>();
defineSlots<{ default(): unknown }>();
const open = ref(false);

/** The words on the pill, so a voice command or a screen reader finds what is seen. */
function label(): string {
  return props.value ? `${props.name}: ${props.value} ${props.extra ?? ''}`.trim() : props.name;
}
</script>

<template>
  <span class="k-filter-chip filter-chip" :class="{ 'k-filter-chip--empty': !value }">
    <span
      class="filter-opener"
      role="button"
      tabindex="0"
      aria-haspopup="true"
      :aria-label="label()"
      @click="open = true"
      @keydown.enter.prevent="open = true"
      @keydown.space.prevent="open = true"
    >
      <q-icon v-if="!value" name="add" size="15px" />
      <span v-if="!value">{{ name }}</span>
      <span v-else class="filter-value">{{ value }}</span>
      <span v-if="extra" class="k-mono k-muted spa-text-small">{{ extra }}</span>
      <q-menu v-model="open" no-parent-event class="filter-menu">
        <div class="filter-menu-body"><slot /></div>
      </q-menu>
    </span>
    <!-- The button is the span: a q-icon is always `aria-hidden`, which hid the control. -->
    <span
      v-if="value"
      class="k-muted filter-clear"
      role="button"
      tabindex="0"
      :aria-label="t('transactions.clear_filter', { field: name })"
      @click="$emit('clear')"
      @keydown.enter.prevent="$emit('clear')"
      @keydown.space.prevent="$emit('clear')"
    >
      <q-icon name="close" size="15px" />
    </span>
  </span>
</template>

<style scoped>
.filter-chip {
  gap: 7px;
}
.filter-opener {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}
/* A value that is set reads in ink, as `2a` draws it; only the empty chips are muted. */
.filter-value {
  color: var(--k-ink);
  max-width: 220px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.filter-clear {
  display: inline-flex;
  cursor: pointer;
}
.filter-menu-body {
  padding: 12px;
}
</style>
