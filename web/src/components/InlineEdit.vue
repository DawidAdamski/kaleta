<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script setup lang="ts">
/**
 * One line of text, edited over the button this is put into.
 *
 * Enter saves, once; Escape or a click elsewhere leaves it as it was, and so
 * does Enter on an unchanged text. `save` answers whether it worked: when it did
 * not, the editor stays open with the API's refusal of `field` under it.
 */
import { ref } from 'vue';
import { useFieldErrors } from './fieldErrors';

const {
  value = '',
  field,
  label,
  showLabel = false,
  maxlength = undefined,
  save,
} = defineProps<{
  value?: string;
  /** The API's name for the text. */
  field: string;
  /** Names the field for a screen reader, and for everybody with `showLabel`. */
  label: string;
  showLabel?: boolean;
  maxlength?: number;
  save: (text: string) => Promise<boolean>;
}>();
const open = ref(false);
const text = ref('');
const saving = ref(false);
const { clear, errorProps } = useFieldErrors([field], open);

function reset(): void {
  clear();
  text.value = value;
}

async function submit(): Promise<void> {
  if (saving.value) return;
  if (text.value === value) {
    open.value = false;
    return;
  }
  clear();
  saving.value = true;
  try {
    if (await save(text.value)) open.value = false;
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <q-menu v-model="open" cover class="q-popup-edit" @before-show="reset">
    <form novalidate @submit.prevent="submit">
      <q-input
        v-model="text"
        dense
        autofocus
        :maxlength="maxlength"
        :label="showLabel ? label : undefined"
        :aria-label="label"
        v-bind="errorProps(field)"
      />
    </form>
  </q-menu>
</template>
