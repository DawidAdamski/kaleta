<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * One part of the query's sentence: the word it reads, and the menu that changes
 * it, opened by a click, Enter or Space. A part that takes a field from the rail
 * (`accepts`) lights up while one is dragged and takes it when it is dropped.
 * An unused optional part offers itself with a plus; a part the query ignores is
 * greyed and opens nothing.
 */
import { ref } from 'vue';
import { FIELD_TYPE, readField, type DragGroup } from './dragField';

const props = defineProps<{
  text: string;
  empty?: boolean;
  disabled?: boolean;
  accepts?: DragGroup;
  invalid?: boolean;
}>();
const emit = defineEmits<{ drop: [key: string] }>();
defineSlots<{ default(scope: { close: () => void }): unknown }>();
const open = ref(false);

function show(): void {
  if (!props.disabled) open.value = true;
}

function close(): void {
  open.value = false;
}

function over(event: DragEvent): void {
  // Without it the browser refuses the drop and the part never hears of it.
  if (props.accepts !== undefined && event.dataTransfer?.types.includes(FIELD_TYPE[props.accepts]))
    event.preventDefault();
}

function dropped(event: DragEvent): void {
  if (props.accepts === undefined || event.dataTransfer === null) return;
  const key = readField(event.dataTransfer, props.accepts);
  if (key === undefined) return;
  event.preventDefault();
  emit('drop', key);
}
</script>

<template>
  <span
    class="k-slot sentence-slot"
    :class="{
      'k-slot--drop': accepts !== undefined && !disabled,
      'k-slot--empty': empty,
      'k-slot--disabled': disabled,
      'sentence-slot--invalid': invalid,
    }"
    role="button"
    :tabindex="disabled ? -1 : 0"
    :aria-disabled="disabled ? 'true' : undefined"
    :aria-invalid="invalid ? 'true' : undefined"
    aria-haspopup="true"
    @click="show"
    @keydown.enter.prevent="show"
    @keydown.space.prevent="show"
    @dragover="over"
    @drop="dropped"
  >
    <q-icon v-if="empty" name="add" />
    <span>{{ text }}</span>
    <q-icon v-if="!empty && !disabled" name="expand_more" />
    <q-menu v-if="!disabled" v-model="open" no-parent-event class="sentence-menu">
      <slot :close="close" />
    </q-menu>
  </span>
</template>

<style scoped>
.sentence-slot {
  white-space: nowrap;
}
.sentence-slot--invalid {
  border-color: var(--k-error-ink);
}
</style>
